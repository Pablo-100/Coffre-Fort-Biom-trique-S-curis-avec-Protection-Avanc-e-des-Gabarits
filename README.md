# ![Python](https://img.shields.io/badge/Python-3.10+-blue) ![OpenCV](https://img.shields.io/badge/OpenCV-4.8-green) ![SpeechBrain](https://img.shields.io/badge/SpeechBrain-1.0-orange) ![License](https://img.shields.io/badge/License-MIT-yellow) ![Status](https://img.shields.io/badge/Status-V2%20Scanner%20Ready-blueviolet)

# 🔬 Système Biométrique Multimodal

## Authentification par empreinte digitale et voix

Application desktop locale en Python/Tkinter pour enrôler et vérifier

- une identité par empreinte digitale (image)
- une identité vocale (Speaker Verification ECAPA-TDNN)

Pensé pour un usage local, pédagogique et extensible, sans cloud runtime.

---

## 1. Header

Ce dépôt fournit un démonstrateur biométrique multimodal avec:

- interface graphique complète
- base SQLite locale
- pipelines empreinte + voix
- journalisation des décisions MATCH / NO MATCH

---

## 2. Table des matières

- [1. Header](#1-header)
- [2. Table des matières](#2-table-des-matières)
- [3. Aperçu du système](#3-aperçu-du-système)
- [3.1 Écart avec la proposition de coffre-fort biométrique](#31-écart-avec-la-proposition-de-coffre-fort-biométrique)
- [4. Architecture — Diagramme Mermaid](#4-architecture--diagramme-mermaid)
- [5. Flux de fonctionnement — Diagrammes Mermaid](#5-flux-de-fonctionnement--diagrammes-mermaid)
- [6. Installation](#6-installation)
- [7. Utilisation rapide](#7-utilisation-rapide)
- [8. Structure du projet — Diagramme Mermaid](#8-structure-du-projet--diagramme-mermaid)
- [9. Technologies utilisées](#9-technologies-utilisées)
- [10. Données demo](#10-données-demo)
- [11. API interne (pour les développeurs)](#11-api-interne-pour-les-développeurs)
- [12. Configuration](#12-configuration)
- [13. Tests](#13-tests)
- [14. Roadmap — Diagramme Mermaid](#14-roadmap--diagramme-mermaid)
- [15. FAQ](#15-faq)
- [16. Licence & Auteur](#16-licence--auteur)

---

## 3. Aperçu du système

Le projet `biometric-system` implémente une chaîne biométrique multimodale complète,
avec acquisition, prétraitement, extraction, matching, vérification vocale,
logs d’authentification et panneau de configuration.

Le système est 100% local:

- aucune API distante obligatoire
- données stockées en SQLite
- modèles et références conservés sur disque

### Tableau des fonctionnalités

| Fonctionnalité | Technologie | Statut |
|---|---|---|
| Chargement image empreinte (PNG/JPG) | OpenCV + PIL | ✅ |
| Prétraitement + squelette | OpenCV + scikit-image | ✅ |
| Extraction minuties (T/B + angle) | NumPy | ✅ |
| Matching minuties (distance/angle/type) | Module local `matcher.py` | ✅ |
| Capture micro avec countdown | PyAudio | ✅ |
| Voiceprint ECAPA-TDNN | SpeechBrain + PyTorch | ✅ |
| Vérification par cosine similarity | NumPy + embeddings L2 | ✅ |
| Logs filtrables dans GUI | Tkinter + SQLite | ✅ |
| Coffre-fort AES-256 dérivé de l'empreinte | PyCryptodome + chiffrement GCM | ✅ |
| Gabarits tatoués avant stockage | LSB + signature SHA-256 | ✅ |
| Logs signés à l'écriture | SHA-256 + journalisation | ✅ |
| Paramètres runtime | `settings_panel.py` + `config.json` | ✅ |
| Scanner empreinte ESP32 (UART/COM) | `capture_v2.py` + PySerial | ✅ |
| Dataset demo idempotent | `generate_demo_data.py` | 🔄 |
| Scénarios tests enrichis | `demo_test.py` | 🔄 |
| API REST externe | Non implémentée (V3) | 📋 |

### 3. 🎤 Module Vocal : `SpeechBrain` & `ECAPA-TDNN`
- **Enregistrement Audio** : L'interface capture la voix avec un *pre-emphasis* pour accentuer les hautes fréquences.
- **Extraction des Caractéristiques** : Le modèle pré-entraîné `ECAPA-TDNN` traite l'audio pour produire un vecteur d'identité (Voiceprint).
- **Vérification** : La similarité cosinus (Cosine Similarity) est calculée entre l'enregistrement actuel et la référence de base. Si le score dépasse le seuil, l'accès est autorisé.

### 4. 📂 Module "Coffre-Fort" (Vault) : `BiometricFileVault`
- **Sécurité AES-256-GCM** : Protection des fichiers sensibles garantissant la confidentialité et l'intégrité de la donnée.
- **Dérivation de Clé (PBKDF2)** : La clé de chiffrement (32 bytes) est générée dynamiquement à partir des minuties d'empreinte digitale via 200 000 itérations PBKDF2 avec un sel cryptographique aléatoire.
- **Authentification par Tatouage** : Le déchiffrement échouera si le gabarit (minutiae JSON) a été altéré (vérification de la signature SHA-256 LSB avant l'accès).
- **Principe Strict** : Sans la bonne empreinte digitale physique (produisant des minuties correspondantes), la clé ne peut pas être reconstituée. Le système est protégé à la fois contre le vol du fichier chiffré et le vol du modèle biométrique.

### 5. 🖥️ Interface Utilisateur : `CustomTkinter`

### 3.1 Écart avec la proposition de coffre-fort biométrique

La proposition que tu as donnée vise un coffre-fort biométrique sécurisé. Le dépôt actuel couvre déjà l'authentification biométrique, mais pas encore toute la chaîne de sécurité annoncée. Le tableau ci-dessous résume l'écart réel.

| Élément de la proposition | État dans le dépôt | Ce qu'il faut ajouter |
|---|---|---|
| Enregistrement et vérification d'empreintes digitales | Présent | Rien de bloquant |
| Chiffrement AES-256 de fichiers avec clé dérivée de l'empreinte | Présent | Le panneau coffre-fort chiffre et déchiffre des fichiers avec une clé dérivée du gabarit |
| Protection forte du gabarit par tatouage avant stockage | Présent | Les gabarits sont désormais tatoués avant l'écriture en base |
| Journalisation des opérations avec tatouage des logs | Présent | Les logs sont signés à l'écriture pour garantir leur intégrité |
| Interface de gestion des fichiers chiffrés | Présent | Le panneau coffre-fort permet de chiffrer, déchiffrer et consulter l'historique |
| Détection d'utilisateur non autorisé / blocage / alerte | Présent | Le système bloque temporairement après plusieurs échecs et notifie l'utilisateur |
| Conformité RGPD pour les données biométriques | Absent | Ajouter consentement, rétention, suppression, export et minimisation des données |
| Simulation d'attaque de vol de base | Présent | `scripts/simulate_attack.py` démontre le blocage et l'échec du déchiffrement |

En pratique, la version actuelle est donc un système biométrique multimodal, tandis que la proposition décrit une version plus avancée orientée coffre-fort sécurisé.

### Compléments à prévoir pour coller à la proposition

- Définir un scénario d'intrusion avec blocage automatique et notification.

---

## 4. Architecture — Diagramme Mermaid

```mermaid
graph TB
    U[Utilisateur]
    GUI[Interface Tkinter]

    subgraph PANELS[Panels GUI]
      FP_PANEL[fp_panel.py]
      SND_PANEL[snd_panel.py]
      LOGS_PANEL[logs_panel.py]
      SETTINGS_PANEL[settings_panel.py]
    end

    subgraph FP[Module Empreinte]
      CAP[capture_v1.py]
      CAP2[capture_v2.py]
      PRE[preprocess.py]
      EXT[extract.py]
      MAT[matcher.py]
    end

    subgraph SND[Module Son]
      REC[recorder.py]
      EMB[embedder.py]
      VER[verifier.py]
    end

    subgraph DATA[Données]
      DB[(SQLite: biometric.db)]
      FP_REF[data/fingerprints]
      SND_REF[data/sound_refs]
      AUTH_LOG[auth_log + sound_log]
    end

    U --> GUI
    GUI --> FP_PANEL
    GUI --> SND_PANEL
    GUI --> LOGS_PANEL
    GUI --> SETTINGS_PANEL

    FP_PANEL --> CAP --> PRE --> EXT --> MAT --> DB
    FP_PANEL --> CAP2 --> DB
    SND_PANEL --> REC --> EMB --> VER --> DB

    DB --> FP_REF
    DB --> SND_REF
    DB --> AUTH_LOG
    SETTINGS_PANEL --> DB
    LOGS_PANEL --> DB
```

---

## 5. Flux de fonctionnement — Diagrammes Mermaid

### 5.1 Empreinte digitale

```mermaid
sequenceDiagram
    actor User as Utilisateur
    participant GUI as GUI (fp_panel)
    participant CAP as FingerprintModule
    participant PRE as Preprocessor
    participant EXT as Extractor
    participant MAT as Matcher
    participant DB as SQLite

    User->>GUI: Charger image empreinte
    GUI->>CAP: load_fingerprint_image(path)
    CAP-->>GUI: image grayscale
    GUI->>PRE: preprocess(image)
    PRE-->>GUI: squelette
    GUI->>EXT: extract_minutiae(squelette)
    EXT-->>GUI: liste minuties

    User->>GUI: Choisir utilisateur + Comparer
    GUI->>MAT: authenticate(user_id, query_minutiae, db)
    MAT->>DB: get_fingerprint_ref(user_id)
    DB-->>MAT: minutiae ref
    MAT->>MAT: match(ref, query, threshold)
    MAT->>DB: log_auth(module=fingerprint)
    MAT-->>GUI: score + is_match
    GUI-->>User: ✅ MATCH / ❌ NO MATCH
```

### 5.2 Vérification vocale

```mermaid
sequenceDiagram
    actor User as Utilisateur
    participant GUI as GUI (snd_panel)
    participant REC as SoundRecorder
    participant EMB as VoiceEmbedder (ECAPA-TDNN)
    participant VER as SpeakerVerifier
    participant DB as SQLite

    Note over GUI,EMB: Démarrage app: préchargement du modèle vocal

    User->>GUI: Enrôler voix (5s)
    GUI->>REC: record_with_countdown(...)
    REC-->>GUI: audio float32
    GUI->>VER: enroll(user_id, audio, db)
    VER->>EMB: extract_embedding(audio)
    EMB-->>VER: embedding L2
    VER->>DB: save_sound_ref(...)
    VER-->>GUI: success

    User->>GUI: Vérifier identité (3s)
    GUI->>REC: record_with_countdown(...)
    REC-->>GUI: audio float32
    GUI->>VER: verify(user_id, audio, db)
    VER->>DB: get_sound_ref(user_id)
    DB-->>VER: embedding_ref
    VER->>EMB: extract_embedding(query)
    EMB-->>VER: embedding_query
    VER->>VER: cosine similarity + threshold
    VER->>DB: log_auth(module=son) + sound_log
    VER-->>GUI: score_pct + is_match
    GUI-->>User: ✅ VOIX RECONNUE / ❌ NON RECONNUE
```

---

## 6. Installation

### Prérequis

- Python 3.10+
- Microphone (écouteurs jack/USB)
- Scanner ESP32/CP210x (optionnel, requis pour V2 hardware)
- 500MB espace disque (modèle ECAPA-TDNN)

### Étapes

```bash
# 1. Cloner le projet
git clone https://github.com/<votre-org>/biometric-system.git
cd biometric-system

# 2. Créer environnement virtuel
python -m venv venv

# 3. Activer
venv\Scripts\activate      # Windows
source venv/bin/activate   # Linux/Mac

# 4. Installer les dépendances
pip install --upgrade pip
pip install -r requirements.txt

# 5. Lancer (génère les données demo auto)
python main.py
```

### Installation PyAudio (note spéciale Windows)

```bash
pip install pipwin
pipwin install pyaudio
```

### Note SpeechBrain sous Windows

Le projet force `LocalStrategy.COPY` au chargement du modèle pour éviter
les erreurs de privilège symlink (`WinError 1314`).

---

## 7. Utilisation rapide

### Module Empreinte

Étapes recommandées:

1. Ouvrir l’onglet **Empreinte**.
2. Cliquer sur **Charger image empreinte**.
3. Contrôler la vue “Squelette & Minuties”.
4. Sélectionner l’utilisateur de référence.
5. Cliquer sur **Comparer**.
6. Lire le score + décision.

```text
[Onglet Empreinte]
┌─────────────────────────────────────────────┐
│  Image originale  │  Identification         │
│  ┌─────────────┐  │  Utilisateur: [Alice ▼] │
│  │   [image]   │  │                         │
│  └─────────────┘  │  [🔍 Comparer]           │
│                   │                         │
│  Squelette        │  ✅ MATCH — Score: 83%  │
└─────────────────────────────────────────────┘
```

### Module Son

Étapes recommandées:

1. Ouvrir l’onglet **Son**.
2. Sélectionner utilisateur + microphone.
3. Cliquer sur **Enregistrer ma voix** (enrôlement).
4. Cliquer sur **Vérifier mon identité**.
5. Lire la qualité audio et le score final.

```text
[Onglet Son]
┌─────────────────────────────────────────────┐
│  🔴 ENRÔLEMENT    │  🎤 VÉRIFICATION         │
│  Parlez 5 sec     │  Parlez 3 sec            │
│  [🔴 Enregistrer] │  [🎤 Vérifier]           │
│                   │  ✅ VOIX RECONNUE 83%    │
└─────────────────────────────────────────────┘
```

### Conseils terrain

- Garder la même distance micro (10-20 cm).
- Éviter les environnements bruyants.
- Refaire l’enrôlement après changement micro/voix.
- Ajuster les seuils si faux positifs/faux négatifs.

---

## 8. Structure du projet — Diagramme Mermaid

```mermaid
graph LR
    ROOT[biometric-system]
    ROOT --> MAIN[main.py]
    ROOT --> CFG[config.json]
    ROOT --> REQ[requirements.txt]
    ROOT --> DATA[data]
    ROOT --> GUI[gui]
    ROOT --> MOD[modules]
    ROOT --> SCRIPTS[scripts]

    DATA --> DBFILE[biometric.db]
    DATA --> DBPY[database.py]
    DATA --> FPDATA[fingerprints]
    DATA --> SNDDATA[sound_refs]

    GUI --> MW[main_window.py]
    GUI --> FPANEL[fp_panel.py]
    GUI --> SPANEL[snd_panel.py]
    GUI --> LPANEL[logs_panel.py]
    GUI --> SETP[settings_panel.py]
    GUI --> WIDGETS[widgets.py]

    MOD --> MFP[fingerprint]
    MOD --> MSND[sound]

    MFP --> CAPTURE[capture_v1.py]
    MFP --> CAPTUREV2[capture_v2.py]
    MFP --> PREP[preprocess.py]
    MFP --> EXTRACT[extract.py]
    MFP --> MATCHER[matcher.py]

    MSND --> RECORDER[recorder.py]
    MSND --> EMBEDDER[embedder.py]
    MSND --> VERIFIER[verifier.py]

    SCRIPTS --> GEN[generate_demo_data.py]
    SCRIPTS --> TEST[demo_test.py]
```

---

## 9. Technologies utilisées

| Lib | Version | Usage |
|---|---|---|
| opencv-python | >=4.8.0 | Lecture image, conversion, filtres, seuillage |
| scikit-image | >=0.21.0 | Squelettisation de l’empreinte |
| numpy | >=1.24.0 | Calcul matriciel, minuties, embeddings |
| scipy | >=1.11.0 | WAV I/O (`scipy.io.wavfile`) |
| pyaudio | >=0.2.13 | Capture micro temps réel |
| Pillow | >=10.0.0 | Rendu image/Tkinter |
| speechbrain | >=1.0.0 | Speaker verification ECAPA-TDNN |
| torch | >=2.0.0 | Inference deep learning |
| torchaudio | >=2.0.0 | Compatibilité audio PyTorch |
| huggingface-hub | >=0.20.0 | Téléchargement/caching modèle |
| pyserial | >=3.5 | Communication série ESP32 (V2) |

---

## 10. Données demo

### Ce que génère le script actuel

Le script `scripts/generate_demo_data.py` est idempotent.
Il crée/complète automatiquement:

- utilisateurs demo: Alice, Bob, Charlie
- références empreinte dans `data/fingerprints`
- références sonores dans `data/sound_refs`

### Jeu démo étendu (scénario de démonstration)

Pour une démo plus riche, on peut utiliser 5 profils:

- Alice Martin
- Bob Dupont
- Camille Lefebvre
- David Moreau
- Emma Bernard

Avec:

- 15 images d’empreintes synthétiques (3 par user)
- 3 images imposteurs pour tester NO MATCH

```mermaid
graph LR
    U1[user_1_base.png] --> U1V1[user_1_var1.png]
    U1[user_1_base.png] --> U1V2[user_1_var2.png]

    U2[user_2_base.png] --> U2V1[user_2_var1.png]
    U2[user_2_base.png] --> U2V2[user_2_var2.png]

    U3[user_3_base.png] --> U3V1[user_3_var1.png]
    U3[user_3_base.png] --> U3V2[user_3_var2.png]

    U4[user_4_base.png] --> U4V1[user_4_var1.png]
    U4[user_4_base.png] --> U4V2[user_4_var2.png]

    U5[user_5_base.png] --> U5V1[user_5_var1.png]
    U5[user_5_base.png] --> U5V2[user_5_var2.png]

    IMP1[impostor_1.png]
    IMP2[impostor_2.png]
    IMP3[impostor_3.png]
```

---

## 11. API interne (pour les développeurs)

### FingerprintModule

```python
from modules.fingerprint.matcher import authenticate

result = authenticate(
    user_id=1,
    query_minutiae=minutiae,
    db=db,
    threshold=0.7,
)

# Exemple:
# {
#   "score": 0.83,
#   "matched": 38,
#   "total_ref": 46,
#   "total_query": 44,
#   "is_match": True
# }
```

### SpeakerVerifier

```python
from modules.sound.verifier import SpeakerVerifier

verifier = SpeakerVerifier(config)
result = verifier.verify(user_id=1, audio=audio_array, db=db)

# Exemple:
# {
#   "score": 0.79,
#   "is_match": True,
#   "score_pct": 79,
#   "threshold": 0.75,
#   "enrolled": True
# }
```

### Bonnes pratiques dev

- Réutiliser un `VoiceEmbedder` partagé (préchargé) dans la GUI.
- Journaliser toutes les tentatives via `db.log_auth`.
- Utiliser `Database` comme unique point d’accès SQLite.

---

## 12. Configuration

Chaque paramètre de `config.json` et son impact:

| Paramètre | Défaut | Description | Impact |
|---|---|---|---|
| `fingerprint.threshold` | `0.70` | Seuil décision MATCH empreinte | Plus haut = plus strict |
| `fingerprint.minutiae_border` | `10` | Bord ignoré extraction minuties | Réduit bruit aux bords |
| `fingerprint.max_distance_px` | `20` | Distance max entre minuties | Tolérance spatiale |
| `fingerprint.max_angle_diff_deg` | `15` | Angle max entre minuties | Tolérance orientation |
| `fingerprint.v2_scanner.port` | `COM3` | Port série du scanner V2 | Cible le périphérique ESP32 |
| `fingerprint.v2_scanner.baudrate` | `115200` | Vitesse de liaison série | Synchronisation ESP32/Python |
| `fingerprint.v2_scanner.auto_detect` | `true` | Résolution auto du port | Tolère changement COM dynamique |
| `sound.sample_rate` | `16000` | Fréquence capture audio | Compatibilité modèle |
| `sound.chunk_size` | `1024` | Taille buffer PyAudio | Latence vs stabilité |
| `sound.enroll_duration` | `5` | Durée enrôlement (s) | Plus long = meilleure robustesse |
| `sound.verify_duration` | `3` | Durée vérification (s) | Plus long = score plus stable |
| `sound.verify_threshold` | `0.75` | Seuil décision voix | Plus haut = moins faux positifs |
| `sound.model_dir` | `models/speechbrain_ecapa` | Dossier modèle local | Contrôle cache offline |
| `sound.pre_emphasis` | `0.97` | Pré-accentuation signal | Accentue HF de la voix |
| `db.path` | `data/biometric.db` | Chemin base SQLite | Déplacement du stockage |

### Exemple complet

```json
{
  "fingerprint": {
    "threshold": 0.7,
    "minutiae_border": 10,
    "max_distance_px": 20,
    "max_angle_diff_deg": 15,
    "v2_scanner": {
      "port": "COM3",
      "baudrate": 115200,
      "auto_detect": true
    }
  },
  "sound": {
    "sample_rate": 16000,
    "chunk_size": 1024,
    "enroll_duration": 5,
    "verify_duration": 3,
    "verify_threshold": 0.75,
    "model_dir": "models/speechbrain_ecapa",
    "pre_emphasis": 0.97
  },
  "db": {
    "path": "data/biometric.db"
  }
}
```

---

## 13. Tests

```bash
# Générer les données demo
python scripts/generate_demo_data.py

# Lancer les tests automatiques
python scripts/demo_test.py

# Simuler une attaque sur template/vault
python scripts/simulate_attack.py

# Résultat attendu :
# ✅ 17/20 tests réussis (85%)
```

### Cas couverts à minima

- Match attendu: variantes même user
- No Match attendu: imposteurs
- Cross-user: bon échantillon, mauvais user ciblé

```mermaid
graph TD
    START[Jeu de tests]
    START --> A[Match attendu]
    START --> B[No Match attendu]
    START --> C[Cross-user]

    A --> A1[Variantes même user]
    A --> A2[Voix même user]

    B --> B1[Empreintes imposteurs]
    B --> B2[Voix autre user]

    C --> C1[Bonne empreinte, mauvais user]
    C --> C2[Bonne voix, mauvais user]
```

---

## 14. Roadmap — Diagramme Mermaid

```mermaid
gantt
    title Roadmap Projet Biométrique
    dateFormat YYYY-MM-DD
    section V1 Actuelle
      Empreinte (photos)      :done, 2026-04-01, 2026-04-20
      Speaker Verification    :done, 2026-04-10, 2026-04-25
      GUI Tkinter             :done, 2026-04-15, 2026-04-30
    section V2 Prévue
      Capteur FAC réel        :active, 2026-05-01, 2026-05-15
      Amélioration seuils     :2026-05-10, 2026-05-20
    section V3 Future
      Reconnaissance tatouage :2026-06-01, 2026-06-30
      API REST                :2026-07-01, 2026-07-31
```

---

## 15. FAQ

### Pourquoi PyAudio ne s’installe pas ?

Sur Windows, les wheels peuvent manquer selon la version Python.
Utilisez `pipwin` ou installez les outils de build C/C++.

### Le modèle vocal se télécharge à chaque fois ?

Non. Il est mis en cache local (`models/speechbrain_ecapa` + cache HF).

### Le matching empreinte est trop strict/laxiste ?

Ajustez `threshold`, `max_distance_px`, `max_angle_diff_deg`.

### Fonctionne sur Mac/Linux ?

Oui, avec adaptation dépendances audio locales (PyAudio/drivers).

### Comment ajouter un nouvel utilisateur ?

Depuis l’onglet Empreinte:

1. cliquer `➕ Nouvel utilisateur`
2. saisir le nom
3. enrôler empreinte + voix

---

## 16. Licence & Auteur

### Licence

MIT License.

Ajoutez un fichier `LICENSE` à la racine en cas de diffusion publique.

### Auteur

Projet académique biométrique multimodal.

Objectif:

- apprentissage de pipeline biométrique
- expérimentation locale sans cloud
- base propre pour itérations V2/V3

---

## Annexes pratiques

### Commandes de maintenance

```bash
# Recompiler rapidement le projet
python -m compileall .

# Relancer l'app
python main.py
```

### Check-list livraison

- [ ] Dépendances installées (`pip install -r requirements.txt`)
- [ ] Modèle ECAPA chargé sans erreur
- [ ] Enrôlement empreinte OK
- [ ] Enrôlement voix OK
- [ ] Vérification MATCH / NO MATCH validée
- [ ] Logs visibles dans l’onglet Logs

### Compatibilité

- Windows: supporté
- Linux: supporté (avec dépendances audio)
- macOS: supporté (avec dépendances audio)

### Philosophie du projet

- simplicité d’installation
- lisibilité du code
- modularité par domaine (empreinte/son/gui/data)
- traçabilité des décisions biométriques

---

Fin du README.
