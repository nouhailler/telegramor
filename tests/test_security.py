"""Protection par mot de passe : bibliothèque chiffrée, verrouillage, sauvegardes chiffrées."""

from __future__ import annotations

import os
import time

import pytest

from database.db_manager import Database
from services import backup, vault
from services.personal_data import PersonalData

pytest.importorskip("cryptography")

PW = "correct cheval pile"


@pytest.fixture
def secure(tmp_path, monkeypatch):
    d = tmp_path / "memoire"
    monkeypatch.setenv("TAE_SECURE_DIR", str(d))
    return d


@pytest.fixture
def lib(synthetic_lib, secure):
    db, repo, convs = synthetic_lib
    path = db.path
    PersonalData(db).set_note(convs["Voyage en Italie"].id, 3, "Note secrète sur le train")
    db.close()
    return path, convs


def test_protect_open_save_and_close(lib, secure):
    path, convs = lib
    with pytest.raises(vault.VaultError, match="8 caractères"):
        vault.protect(path, "court")
    vault.protect(path, PW)
    assert not path.exists() and not os.path.exists(str(path) + "-wal")
    enc = vault.vault_path(path)
    data = enc.read_bytes()
    assert vault.is_protected(path) and vault.is_encrypted_file(enc)
    assert oct(enc.stat().st_mode & 0o777) == "0o600"
    for clear in (b"Florence", b"secr\xc3\xa8te", b"SQLite format"):
        assert clear not in data                         # rien de lisible sur le disque
    with pytest.raises(vault.VaultError, match="incorrect"):
        vault.Vault.open(path, "mauvais mot de passe")

    v = vault.Vault.open(path, PW)
    assert v.working.parent.parent == secure and v.working.exists()
    assert oct(v.working.parent.stat().st_mode & 0o777) == "0o700"
    assert not v.modified()
    time.sleep(0.02)                     # horodatage des fichiers à granularité grossière
    with Database(v.working) as db:
        pd = PersonalData(db)
        assert pd.note(convs["Voyage en Italie"].id, 3) == "Note secrète sur le train"
        pd.toggle_favorite(convs["Famille"].id, 1)
    assert v.modified()
    v.close(save=True)
    assert not v.working.exists()

    v2 = vault.Vault.open(path, PW)
    with Database(v2.working) as db:
        assert PersonalData(db).is_favorite(convs["Famille"].id, 1)
    assert v2.check_password(PW) and not v2.check_password("autre chose")
    v2.change_password("nouveau mot de passe")
    v2.close(save=False)
    with pytest.raises(vault.VaultError):
        vault.Vault.open(path, PW)
    v3 = vault.Vault.open(path, "nouveau mot de passe")
    v3.unprotect()
    assert path.exists() and not vault.is_protected(path)
    with Database(path) as db:
        assert PersonalData(db).is_favorite(convs["Famille"].id, 1)


def test_tampered_or_truncated_file_is_rejected(lib, secure):
    path, _ = lib
    vault.protect(path, PW)
    enc = vault.vault_path(path)
    original = enc.read_bytes()
    raw = bytearray(original)
    raw[-40] ^= 0x01
    enc.write_bytes(bytes(raw))
    with pytest.raises(vault.VaultError, match="abîmé"):
        vault.Vault.open(path, PW)
    enc.write_bytes(original[: len(original) // 2])
    with pytest.raises(vault.VaultError):
        vault.Vault.open(path, PW)
    enc.write_bytes(original)
    vault.Vault.open(path, PW).close(save=False)


def test_encrypted_backup_roundtrip(lib, secure, tmp_path):
    path, convs = lib
    vault.protect(path, PW)
    v = vault.Vault.open(path, PW)
    dest = tmp_path / "sauvegarde.tae"
    with Database(v.working) as db:
        backup.create_backup(db, dest, "test", None, include_library=True, vault=v)
    assert vault.is_encrypted_file(dest) and b"secr\xc3\xa8te" not in dest.read_bytes()
    assert not list(tmp_path.glob("*.partiel"))
    with pytest.raises(backup.EncryptedBackupError):
        backup.read_manifest(dest)
    with pytest.raises(vault.VaultError):
        vault.decrypt_backup(dest, "mauvais")
    clear = vault.decrypt_backup(dest, PW)
    assert clear.parent == secure
    man = backup.read_manifest(clear)
    assert backup.LIBRARY in man.contents and man.personal_counts["notes"] == 1
    with Database(v.working) as db:
        PersonalData(db).set_note(convs["Voyage en Italie"].id, 3, None)
        backup.restore_personal_data(db, clear)
        assert PersonalData(db).note(convs["Voyage en Italie"].id, 3)
    vault.discard_if_temporary(clear)
    assert not clear.exists()
    v.close()


def test_cli_import_into_protected_library(tmp_path, secure, monkeypatch, capsys):
    import main
    from tests.conftest import build_synthetic_exports
    a, b = build_synthetic_exports(tmp_path / "exports")
    db_path = tmp_path / "cli.sqlite"
    assert main.main(["--db", str(db_path), "importer", str(a), "--enregistrer"]) == 0
    vault.protect(db_path, PW)
    monkeypatch.setattr("getpass.getpass", lambda *_a: PW)
    assert main.main(["--db", str(db_path), "importer", str(b), "--enregistrer"]) == 0
    assert not db_path.exists()
    v = vault.Vault.open(db_path, PW)
    with Database(v.working) as db:
        assert db.conn.execute("SELECT COUNT(*) FROM archives").fetchone()[0] == 2
    v.close(save=False)
    monkeypatch.setattr("getpass.getpass", lambda *_a: "faux mot de passe")
    assert main.main(["--db", str(db_path), "importer", str(b), "--enregistrer"]) == 2


def test_main_window_protect_lock_and_close(qapp, tmp_path, secure, monkeypatch):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QMessageBox

    from app.main_window import MainWindow
    from app.settings import AppSettings
    from database.repositories import LibraryRepository
    from importer.import_manager import import_path
    from tests.conftest import build_synthetic_exports
    from ui import security_dialogs
    a, _b = build_synthetic_exports(tmp_path / "exports")
    path = tmp_path / "lib.sqlite"
    with Database(path) as db:
        LibraryRepository(db).save_import(import_path(a), a)
    st = AppSettings(QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    st.s.clear()
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    restarts = []
    monkeypatch.setattr(MainWindow, "_restart", lambda self: restarts.append(1))

    w = MainWindow(path, st)
    assert not w.act_lock.isEnabled()
    dlg = security_dialogs.ProtectionDialog(None, 15, w)
    dlg.new1.setText(PW)
    dlg.new2.setText(PW + "x")
    got = []
    dlg.protect_requested.connect(got.append)
    dlg._protect()
    assert not got and "correspondent" in dlg.error.text()
    dlg.new2.setText(PW)
    dlg._protect()
    assert got == [PW]
    w._protect_library(PW)
    assert restarts and vault.is_protected(path) and not path.exists()

    # Redémarrage : déverrouillage puis fenêtre sur la copie de travail
    unlock = security_dialogs.UnlockDialog(path)
    unlock.password.setText("faux mot de passe")
    unlock.try_unlock()
    assert unlock.vault is None and "incorrect" in unlock.error.text()
    unlock.password.setText(PW)
    unlock.try_unlock()
    v = unlock.vault
    w2 = MainWindow(path, st, vault=v)
    assert w2.act_lock.isEnabled() and "🔒" in w2.windowTitle()
    assert w2.library_path == path and str(w2.db.path) == str(v.working)
    w2.show()
    w2.personal.toggle_favorite(w2.repo.list_conversations()[0].id, 1)
    shown = []
    monkeypatch.setattr(security_dialogs.LockDialog, "exec", lambda self: (shown.append(self), 1)[1])
    before = vault.vault_path(path).read_bytes()
    w2.lock()
    assert shown and w2.isVisible() and not w2._locked
    assert vault.vault_path(path).read_bytes() != before            # rechiffrée au verrouillage
    lock = security_dialogs.LockDialog(v)
    lock.password.setText("faux")
    lock.try_unlock()
    assert "incorrect" in lock.error.text()
    st.lock_minutes = 1
    w2._last_activity -= 120
    w2._security_tick()
    assert len(shown) == 2                                          # verrouillage après inactivité
    prot = security_dialogs.ProtectionDialog(v, 1, w2)
    prot.current.setText("faux")
    prot._change()
    assert "incorrect" in prot.error.text()
    w2.close()
    assert not v.working.exists()
    v3 = vault.Vault.open(path, PW)
    with Database(v3.working) as db:
        assert db.conn.execute("SELECT COUNT(*) FROM user_favorites").fetchone()[0] == 1
    v3.close(save=False)
