# Version ESPHome

Cette version embarque le contrôle du robot sur ESP32 et expose les commandes à
ESPHome, puis à Home Assistant.

## Contenu

- `components/im_master_robot/`
  Composant externe ESPHome.
- `examples/im_master_robot_example.yaml`
  Exemple complet.
- `examples/fix_espidf_local_framework_paths.py`
  Correctif de build pour le builder ESP-IDF local utilisé par ESPHome.
- `examples/dependencies.lock`
  Lockfile ESP-IDF embarqué pour stabiliser la résolution des composants.
- `examples/managed_components/espressif__mdns/`
  Copie vendorisée du composant géré téléchargé lors de la validation.
- `examples/secrets.yaml`
  Fichier neutre à personnaliser.
- `examples/secrets.example.yaml`
  Copie de référence pour repartir d'un exemple propre.

## Prérequis

- un ESP32 avec BLE
- ESPHome installé sur la machine de build
- Home Assistant optionnel mais recommandé pour l'usage final
- lors d'un premier build sur une machine neuve, un accès internet peut encore
  être nécessaire pour les paquets PlatformIO/ESP-IDF non déjà présents en cache

## Structure du composant

Le composant fournit :

- un bloc principal `im_master_robot:`
- des `button` pour des impulsions courtes
- des `switch` pour des commandes continues

## Avant compilation

### 1. Préparer les secrets Wi-Fi

Éditez `examples/secrets.yaml`, ou recopiez `examples/secrets.example.yaml`
si vous voulez repartir d'un exemple vierge, puis renseignez :

- `wifi_ssid`
- `wifi_password`

### 2. Personnaliser l'exemple

Dans `examples/im_master_robot_example.yaml`, modifiez au minimum :

- `api.encryption.key`
- `ota.password`
- `controller_id`

Optionnellement, si vous connaissez déjà ces valeurs, renseignez aussi :

- `robot_id`
- `control_type`

Sinon laissez `auto_discover: true`.

## Compilation

Depuis `esphome/examples/` :

```bash
esphome compile im_master_robot_example.yaml
```

Si la machine possède déjà les dépendances PlatformIO/ESP-IDF en cache, la
reconstruction sera plus stable. Sinon, un premier téléchargement peut être
nécessaire.

## Flash USB

Pour forcer le flash série :

```bash
esphome run im_master_robot_example.yaml --device /dev/ttyUSB0
```

Ou avec un chemin stable :

```bash
esphome run im_master_robot_example.yaml --device /dev/serial/by-id/...
```

## Intégration Home Assistant

Une fois le firmware démarré et connecté au Wi-Fi :

1. détecter le device ESPHome dans Home Assistant
2. l'ajouter via l'intégration ESPHome
3. utiliser les entités exposées

## Expérience utilisateur

### Boutons impulsionnels

- `Robot Pulse Forward`
- `Robot Pulse Backward`
- `Robot Pulse Left`
- `Robot Pulse Right`
- `Robot Stop`

Ces boutons reproduisent le comportement "commande courte puis stop".

### Switches continus

- `Robot Hold Forward`
- `Robot Hold Backward`
- `Robot Hold Left`
- `Robot Hold Right`

Ces entités servent au mode "maintenir actif". Leur intérêt principal est
d'offrir une meilleure UX dans Home Assistant qu'un simple `button`.

## Paramètres importants

- `drive_duration`
  Durée d'une impulsion.
- `stop_hold_time`
  Temps de maintien de la trame stop si `keep_alive` est désactivé.
- `continuous_timeout`
  Garde-fou de sécurité pour arrêter automatiquement un mouvement continu.
- `keep_alive`
  Maintient une trame stop active quand le robot est prêt.

## Refaire le projet proprement

Ordre recommandé :

1. valider d'abord le robot avec la version Python
2. relever `controller_id`, `robot_id`, `control_type`
3. reporter ces valeurs dans le YAML ESPHome
4. flasher l'ESP32 en USB
5. intégrer dans Home Assistant

## Note de build

Le fichier `fix_espidf_local_framework_paths.py` est inclus parce que ce projet
a nécessité un contournement pour le builder local `.platformio-local` utilisé
par ESPHome avec ESP-IDF sur cette plateforme.

Le fichier `dependencies.lock` est aussi fourni pour éviter que la résolution
des composants ESP-IDF dérive selon l'état du registre distant.

Le dossier `managed_components/espressif__mdns/` est inclus pour permettre de
recompiler le projet avec moins de dépendance au registre Espressif.
