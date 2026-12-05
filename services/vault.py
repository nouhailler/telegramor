"""Protection de la bibliothèque par mot de passe (chiffrement au repos).

Fonctionnement
--------------
- Sur le disque, la bibliothèque protégée n'existe que sous forme chiffrée :
  `bibliotheque.sqlite.chiffre` (AES-256-GCM, clé dérivée du mot de passe par
  scrypt). Le fichier en clair est supprimé à l'activation.
- À l'ouverture, après saisie du mot de passe, une copie de travail en clair
  est déchiffrée dans un répertoire en mémoire vive, privé à l'utilisateur
  (`$XDG_RUNTIME_DIR`, ou `/dev/shm`), jamais sur le disque lorsque c'est
  possible. Elle est rechiffrée régulièrement, au verrouillage et à la
  fermeture, puis effacée.
- Les sauvegardes créées pendant que la protection est active sont chiffrées
  avec le même mot de passe.

Limites (documentées pour l'utilisateur) : pendant que Telegramor est ouvert,
la copie de travail en mémoire est lisible par l'utilisateur système (comme
toute application ouverte) ; un mot de passe oublié ne peut pas être
récupéré ; la suppression du fichier en clair n'efface pas physiquement les
anciens blocs d'un disque SSD.

Bibliothèques Python : `cryptography` (paquet Debian python3-cryptography) et
`hashlib.scrypt` de la bibliothèque standard.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import sqlite3
import struct
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

MAGIC = b"TAEVAULT\x01"
SUFFIX = ".chiffre"
CHUNK = 1 << 20                      # 1 Mio par bloc chiffré
SCRYPT_N, SCRYPT_R, SCRYPT_P = 1 << 15, 8, 1
CHECK_PLAIN = b"telegramor-ok"
MIN_PASSWORD = 8
APP_DIR = "telegram-archive-explorer"


class VaultError(Exception):
    """Mot de passe incorrect, fichier abîmé ou composant absent (message lisible)."""


def available() -> bool:
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: F401
        return True
    except ImportError:
        return False


def _aesgcm(key: bytes):
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as exc:  # pragma: no cover - dépend de l'installation
        raise VaultError("Le chiffrement nécessite le paquet python3-cryptography.") from exc
    return AESGCM(key)


def vault_path(db_path: Path) -> Path:
    db_path = Path(db_path)
    return db_path.with_name(db_path.name + SUFFIX)


def is_protected(db_path: Path) -> bool:
    return vault_path(db_path).is_file()


def is_encrypted_file(path: Path) -> bool:
    try:
        with open(path, "rb") as f:
            return f.read(len(MAGIC)) == MAGIC
    except OSError:
        return False


def check_password_strength(password: str) -> str | None:
    """Message d'erreur si le mot de passe est trop faible, sinon None."""
    if len(password) < MIN_PASSWORD:
        return f"Le mot de passe doit contenir au moins {MIN_PASSWORD} caractères."
    if len(set(password)) < 4:
        return "Le mot de passe est trop répétitif."
    return None


def secure_dir() -> tuple[Path, bool]:
    """Répertoire privé pour les copies en clair ; (chemin, en mémoire vive ?).

    Linux : $XDG_RUNTIME_DIR ou /dev/shm (mémoire vive), droits 0700, propriétaire
    vérifié. Windows : il n'existe pas de dossier en mémoire vive ; la copie va
    dans %LOCALAPPDATA%\\telegram-archive-explorer\\travail, privé à l'utilisateur
    par les droits (ACL) du profil Windows, mais SUR LE DISQUE (signalé à
    l'utilisateur)."""
    candidates = []
    if os.environ.get("TAE_SECURE_DIR"):                     # tests
        candidates.append((Path(os.environ["TAE_SECURE_DIR"]), True))
    uid = os.getuid() if hasattr(os, "getuid") else None
    if os.name == "nt":
        from database.db_manager import user_data_dir
        candidates.append((user_data_dir() / "travail", False))
    else:
        if os.environ.get("XDG_RUNTIME_DIR"):
            candidates.append((Path(os.environ["XDG_RUNTIME_DIR"]) / APP_DIR, True))
        if Path("/dev/shm").is_dir():
            candidates.append((Path("/dev/shm") / f"{APP_DIR}-{uid}", True))
        candidates.append((Path(tempfile.gettempdir()) / f"{APP_DIR}-{uid}", False))
    for path, in_memory in candidates:
        try:
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
            if uid is not None:                  # POSIX : refuser un dossier appartenant à un autre
                if path.stat().st_uid != uid:
                    continue
                os.chmod(path, 0o700)
            return path, in_memory
        except OSError:
            continue
    raise VaultError("Aucun répertoire privé disponible pour la copie de travail.")


# --------------------------------------------------------------------------- #
# Clé et format de fichier
# --------------------------------------------------------------------------- #

@dataclass
class VaultKey:
    key: bytes
    salt: bytes
    n: int = SCRYPT_N
    r: int = SCRYPT_R
    p: int = SCRYPT_P


def derive(password: str, salt: bytes | None = None, n: int = SCRYPT_N, r: int = SCRYPT_R,
           p: int = SCRYPT_P) -> VaultKey:
    salt = salt or os.urandom(16)
    key = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=32,
                         maxmem=256 * 1024 * 1024)
    return VaultKey(key, salt, n, r, p)


def _header(key: VaultKey, kind: str) -> bytes:
    nonce = os.urandom(12)
    check = nonce + _aesgcm(key.key).encrypt(nonce, CHECK_PLAIN, b"check")
    data = {"format": "telegramor-chiffre", "version": 1, "kind": kind, "kdf": "scrypt", "n": key.n,
            "r": key.r, "p": key.p, "salt": base64.b64encode(key.salt).decode(), "chunk": CHUNK,
            "check": base64.b64encode(check).decode(), "created": datetime.now().isoformat(timespec="seconds")}
    return json.dumps(data, sort_keys=True).encode()


def _read_header(f) -> tuple[dict, bytes]:
    if f.read(len(MAGIC)) != MAGIC:
        raise VaultError("Ce fichier n'est pas un fichier chiffré par Telegramor.")
    (size,) = struct.unpack(">I", f.read(4))
    raw = f.read(size)
    try:
        return json.loads(raw), raw
    except (ValueError, UnicodeDecodeError) as exc:
        raise VaultError("En-tête du fichier chiffré illisible.") from exc


def read_header(path: Path) -> dict:
    with open(path, "rb") as f:
        return _read_header(f)[0]


def _aad(header_raw: bytes, index: int, last: bool) -> bytes:
    return hashlib.sha256(header_raw).digest()[:16] + struct.pack(">QB", index, 1 if last else 0)


def unlock_key(path: Path, password: str) -> VaultKey:
    """Clé du fichier chiffré `path` si le mot de passe est correct."""
    hdr = read_header(path)
    key = derive(password, base64.b64decode(hdr["salt"]), int(hdr["n"]), int(hdr["r"]), int(hdr["p"]))
    check = base64.b64decode(hdr["check"])
    try:
        ok = _aesgcm(key.key).decrypt(check[:12], check[12:], b"check") == CHECK_PLAIN
    except Exception:
        ok = False
    if not ok:
        raise VaultError("Mot de passe incorrect.")
    return key


def encrypt_file(src: Path, dst: Path, key: VaultKey, kind: str = "library") -> None:
    """Chiffre `src` vers `dst` (écriture atomique, droits 0600)."""
    dst = Path(dst)
    aes = _aesgcm(key.key)
    header = _header(key, kind)
    partial = dst.with_name(dst.name + ".partiel")
    fd = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "wb") as out, open(src, "rb") as f:
            out.write(MAGIC + struct.pack(">I", len(header)) + header)
            index = 0
            block = f.read(CHUNK)
            while True:
                nxt = f.read(CHUNK) if block else b""
                last = not nxt
                nonce = os.urandom(12)
                ct = aes.encrypt(nonce, block, _aad(header, index, last))
                out.write(nonce + struct.pack(">I", len(ct)) + ct)
                if last:
                    break
                block, index = nxt, index + 1
            out.flush()
            os.fsync(out.fileno())
        os.replace(partial, dst)
        os.chmod(dst, 0o600)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise


def decrypt_file(src: Path, dst: Path, key: VaultKey) -> None:
    aes = _aesgcm(key.key)
    fd = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "wb") as out, open(src, "rb") as f:
            _hdr, header = _read_header(f)
            index = 0
            while True:
                head = f.read(16)
                if len(head) < 16:
                    raise VaultError("Fichier chiffré incomplet (tronqué).")
                nonce, (size,) = head[:12], struct.unpack(">I", head[12:])
                ct = f.read(size)
                last = f.peek(1)[:1] == b"" if hasattr(f, "peek") else False
                try:
                    out.write(aes.decrypt(nonce, ct, _aad(header, index, last)))
                except Exception as exc:
                    raise VaultError("Mot de passe incorrect ou fichier chiffré abîmé.") from exc
                if last:
                    break
                index += 1
    except BaseException:
        Path(dst).unlink(missing_ok=True)
        raise


def snapshot(src_db: Path | sqlite3.Connection, dst: Path) -> None:
    """Copie cohérente d'une base SQLite (API de sauvegarde, sûre en WAL)."""
    Path(dst).unlink(missing_ok=True)
    fd = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.close(fd)
    own = not isinstance(src_db, sqlite3.Connection)
    src = sqlite3.connect(str(src_db), timeout=30) if own else src_db
    try:
        target = sqlite3.connect(str(dst))
        with target:
            src.backup(target)
        target.execute("PRAGMA journal_mode = DELETE")
        target.close()
    finally:
        if own:
            src.close()


def _remove_db_files(path: Path) -> None:
    for suffix in ("", "-wal", "-shm", "-journal"):
        Path(str(path) + suffix).unlink(missing_ok=True)


# --------------------------------------------------------------------------- #
# Bibliothèque protégée
# --------------------------------------------------------------------------- #

def protect(db_path: Path, password: str) -> Path:
    """Chiffre la bibliothèque (connexions FERMÉES) et supprime le fichier en clair."""
    db_path = Path(db_path)
    err = check_password_strength(password)
    if err:
        raise VaultError(err)
    if not db_path.is_file():
        raise VaultError("Bibliothèque introuvable.")
    key = derive(password)
    work, _ = secure_dir()
    tmp = work / f"protection-{os.getpid()}.sqlite"
    try:
        snapshot(db_path, tmp)
        encrypt_file(tmp, vault_path(db_path), key)
        check = work / f"verification-{os.getpid()}.sqlite"      # relecture avant de supprimer le clair
        decrypt_file(vault_path(db_path), check, unlock_key(vault_path(db_path), password))
        same = hashlib.sha256(check.read_bytes()).digest() == hashlib.sha256(tmp.read_bytes()).digest()
        check.unlink(missing_ok=True)
        if not same:
            vault_path(db_path).unlink(missing_ok=True)
            raise VaultError("Vérification du fichier chiffré impossible : la protection n'a pas été activée.")
    finally:
        tmp.unlink(missing_ok=True)
    _remove_db_files(db_path)
    return vault_path(db_path)


class Vault:
    """Bibliothèque protégée ouverte : copie de travail déchiffrée en mémoire."""

    def __init__(self, db_path: Path, key: VaultKey, working: Path, in_memory: bool) -> None:
        self.db_path = Path(db_path)
        self.key = key
        self.working = working
        self.in_memory = in_memory
        self._saved_state = self._state()

    @classmethod
    def open(cls, db_path: Path, password: str) -> "Vault":
        db_path = Path(db_path)
        path = vault_path(db_path)
        key = unlock_key(path, password)
        base, in_memory = secure_dir()
        work = base / hashlib.sha256(str(db_path.resolve()).encode()).hexdigest()[:16]
        work.mkdir(mode=0o700, exist_ok=True)
        working = work / "bibliotheque.sqlite"
        _remove_db_files(working)                  # reste d'une session interrompue : le chiffré fait foi
        decrypt_file(path, working, key)
        return cls(db_path, key, working, in_memory)

    @property
    def path(self) -> Path:
        return vault_path(self.db_path)

    def _state(self) -> tuple:
        """Taille, date et compteur de modifications SQLite de la copie de travail (et du WAL)."""
        out = []
        for suffix in ("", "-wal"):
            try:
                p = str(self.working) + suffix
                st = os.stat(p)
                with open(p, "rb") as f:
                    head = f.read(100)
                out.append((st.st_size, st.st_mtime_ns, head[24:28] if not suffix else head[:32]))
            except OSError:
                out.append(None)
        return tuple(out)

    def modified(self) -> bool:
        return self._state() != self._saved_state

    def save(self, conn: sqlite3.Connection | None = None) -> None:
        """Rechiffre la copie de travail (instantané cohérent)."""
        tmp = self.working.with_name(f"enregistrement-{os.getpid()}.sqlite")
        try:
            snapshot(conn if conn is not None else self.working, tmp)
            encrypt_file(tmp, self.path, self.key)
        finally:
            tmp.unlink(missing_ok=True)
        self._saved_state = self._state()

    def check_password(self, password: str) -> bool:
        k = derive(password, self.key.salt, self.key.n, self.key.r, self.key.p)
        return hmac.compare_digest(k.key, self.key.key)

    def change_password(self, new_password: str, conn: sqlite3.Connection | None = None) -> None:
        err = check_password_strength(new_password)
        if err:
            raise VaultError(err)
        self.key = derive(new_password)
        self.save(conn)

    def encrypt_backup(self, src: Path, dst: Path) -> None:
        encrypt_file(src, dst, self.key, kind="backup")

    def close(self, save: bool = True) -> None:
        if save and self.working.exists():
            self.save()
        _remove_db_files(self.working)
        try:
            self.working.parent.rmdir()
        except OSError:
            pass

    def unprotect(self) -> Path:
        """Remet la bibliothèque en clair à son emplacement (connexions FERMÉES)."""
        snapshot(self.working, self.db_path)
        os.chmod(self.db_path, 0o600)
        self.path.unlink(missing_ok=True)
        _remove_db_files(self.working)
        return self.db_path


def decrypt_backup(path: Path, password: str) -> Path:
    """Déchiffre une sauvegarde chiffrée dans le répertoire privé ; retourne le ZIP en clair."""
    key = unlock_key(path, password)
    base, _ = secure_dir()
    out = base / f"sauvegarde-{os.getpid()}-{os.urandom(4).hex()}.zip"
    decrypt_file(path, out, key)
    return out


def discard_if_temporary(path: Path) -> None:
    """Efface une sauvegarde déchiffrée par decrypt_backup (copie en clair temporaire)."""
    path = Path(path)
    try:
        if path.parent == secure_dir()[0] and path.name.startswith("sauvegarde-"):
            path.unlink(missing_ok=True)
    except (OSError, VaultError):
        pass
