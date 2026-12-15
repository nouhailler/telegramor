import { defineVideoConfig } from '@nouhailler/video-studio'
import tutoriel from './scenarios/tutoriel-fr'

// Telegramor est une application de bureau (Python / Qt) : video-studio filme une page relais
// qui affiche la vraie application, lancée hors écran avec des données fictives.
// Voir video/relais/relais.py ; aucun fichier de l'application n'est modifié.
export default defineVideoConfig({
  name: 'Telegramor',
  app: { command: 'PYTHONDONTWRITEBYTECODE=1 exec .venv/bin/python video/relais/relais.py --port {port}', port: 47613 },
  driver: { type: 'runtime', loadingSelector: 'html.occupe' },
  layout: 'desktop',
  capture: { viewport: { width: 1920, height: 1200 }, deviceScaleFactor: 1, jpegQuality: 95, stepTimeoutMs: 20000, colorScheme: 'light' },
  scenarios: [tutoriel],
  validation: { sourceDirs: ['video/relais'] },
  theme: {
    brand: 'Telegramor',
    logo: '../app/resources/icon.svg',
    colors: {
      bg: '#07111f', bgTop: '#12294a', bgMid: '#0b1a30', surface: '#0f1f36',
      accent: '#5b9de6', accentLight: '#a9ccf5', accentDark: '#3986d8',
      accentSoft: 'rgba(91,157,230,0.14)', accentLine: 'rgba(91,157,230,0.34)', accentInk: '#07111f',
      glowA: 'rgba(91,157,230,0.18)', glowB: 'rgba(139,124,246,0.14)',
    },
    labels: { chapter: 'Chapitre', tutorial: 'Tutoriel', intro: 'Introduction', outro: 'Conclusion' },
  },
  pronunciations: { fr: [[/\bJSON\b/g, 'jisone'], [/\bHTML\b/g, 'H T M L'], [/\bPDF\b/g, 'P D F']] },
})
