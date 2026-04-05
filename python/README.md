# Version Python

Cette version pilote le robot directement depuis Linux via BlueZ et D-Bus.

## Fichiers

- `im_master_robot.py`
  Script principal.
- `requirements.txt`
  Dépendance Python minimale.

## Prérequis

### Système

- Linux avec BlueZ
- accès au bus système D-Bus
- un adaptateur BLE fonctionnel

### Python

- Python 3.11+ recommandé
- `dbus-next`

## Installation

Depuis ce dossier :

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Vérifier l'adaptateur Bluetooth

```bash
bluetoothctl show
```

ou :

```bash
hciconfig -a
```

## Premier test sans radio

```bash
python im_master_robot.py --dry-run
```

Ce mode calcule les trames sans parler à BlueZ.

## Premier test réel

```bash
python im_master_robot.py --verbose
```

Ce lancement :

- génère ou recharge un `controller_id`
- cherche le robot
- affiche la réponse constructeur
- envoie une commande
- envoie ensuite `stop`

## Mode recommandé

```bash
python im_master_robot.py --interactive --verbose
```

Puis :

```text
forward 2
left 1
right 1
backward 1
stop
quit
```

Le mode interactif évite de relancer un nouveau processus à chaque action.

## Exemples utiles

### Avancer 3 secondes

```bash
python im_master_robot.py --action forward --drive-seconds 3
```

### Reculer 1,5 seconde

```bash
python im_master_robot.py --action backward --drive-seconds 1.5
```

### Écouter les manufacturer data BLE sans rien envoyer

```bash
python im_master_robot.py --listen-only --timeout 30
```

### Réutiliser des identifiants connus

```bash
python im_master_robot.py \
  --controller-id "12 34 56" \
  --robot-id "20 00 04" \
  --control-type 99 \
  --action forward \
  --drive-seconds 2
```

## Fichiers générés à l'exécution

Le script crée automatiquement `.im_master_controller_id` dans ce dossier si
aucun `--controller-id` n'est fourni.

Ce fichier contient 3 octets hexadécimaux et ne doit pas être commité.

## Paramètres importants

- `--protocol 99live`
  Protocole validé ici sur le robot étudié.
- `--search-types 99,98`
  Types de recherche testés pendant la découverte.
- `--interactive`
  Garde la session BLE ouverte.
- `--dry-run`
  Débogage sans émission radio.
- `--listen-only`
  Observation passive du trafic constructeur.

## Quand utiliser cette version

Utilisez-la pour :

- valider le protocole
- déboguer la découverte
- capturer les IDs utiles avant passage à ESPHome
