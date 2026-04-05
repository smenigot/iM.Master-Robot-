# iM.Master Robot: package diffusable

Ce dossier contient une version diffusable et autonome du projet, séparée en
deux approches :

- `python/` : contrôle direct depuis Linux via BlueZ et D-Bus
- `esphome/` : composant externe ESPHome pour ESP32, intégrable à
  Home Assistant

La documentation ici vise quelqu'un qui veut reprendre le projet, comprendre
les choix techniques, reconstruire l'environnement et refaire les essais.

## Structure

- `docs/IM_MASTER_PROTOCOL.md`
  Notes sur le protocole BLE reconstruit.
- `python/`
  Version Linux/Python.
- `esphome/`
  Version ESPHome/ESP32.

## Choisir une version

### Version Python

À choisir si vous voulez :

- travailler en reverse engineering ou débogage BLE
- tester rapidement depuis un PC Linux
- garder le contrôle direct des trames envoyées

### Version ESPHome

À choisir si vous voulez :

- piloter le robot via Home Assistant
- avoir un firmware embarqué sur ESP32
- exposer des boutons et des commandes continues à l'interface HA

## Prérequis matériels

- un robot compatible avec l'application Android `iM.Master`
- un adaptateur BLE
- pour la version ESPHome :
  - un ESP32 compatible BLE
  - un câble USB de flash

## Points importants sur le protocole

- le robot n'utilise pas une session GATT classique pour ce cas d'usage
- la découverte se fait par scan BLE + réponse constructeur
- les commandes sont envoyées par advertising BLE
- le protocole validé ici pour ce modèle est `99live`

Les détails utiles sont dans `docs/IM_MASTER_PROTOCOL.md`.

## Reprise rapide

### Python

Consultez `python/README.md`.

### ESPHome

Consultez `esphome/README.md`.

## Ce qui n'est pas diffusé ici

- aucun secret Wi-Fi réel
- aucun artefact de build
- aucun cache `.esphome`
- aucun environnement virtuel
- aucun toolchain PlatformIO/ESP-IDF préinstallé

## Recommandation pratique

Pour refaire le projet proprement :

1. commencer par la version Python pour valider la découverte et les trames
2. noter `controller_id`, `robot_id` et `control_type`
3. passer ensuite à la version ESPHome pour l'intégration Home Assistant
