Cœur IMS natif Kamailio — Laboratoire ESMT Dakar

**Auteur :** Mohamed Bangaly DANFAKHA — ESMT Dakar, Promotion 2026-2028
**Cours :** Réseaux Télécoms Multiservices — Dr. Boudal Niang

Déploiement d'un cœur IMS complet (P-CSCF, I-CSCF, S-CSCF, HSS) en installation native sous Ubuntu 24.04, à base de **Kamailio 6.1** et **PyHSS**, jusqu'à l'établissement d'un appel entre deux abonnés.

## Sommaire

1. [Objectif](#1-objectif)
2. [Architecture](#2-architecture)
3. [Prérequis](#3-prérequis)
4. [Récupérer le dépôt](#4-récupérer-le-dépôt)
5. [Installation](#5-installation)
6. [Création des abonnés](#6-création-des-abonnés)
7. [Configuration des clients SIP](#7-configuration-des-clients-sip)
8. [Lancer un appel](#8-lancer-un-appel)
9. [Vérifications et traces](#9-vérifications-et-traces)
10. [Structure du dépôt](#10-structure-du-dépôt)

---

## 1. Objectif

Déployer un cœur IMS fonctionnel en **installation native** : chaque composant est installé et configuré directement sur le système, sans conteneurs ni solution clé en main.

- Mettre en place les trois CSCF et le HSS avec leurs services de support
- Créer deux abonnés et les enregistrer avec l'authentification **IMS-AKA**
- Établir un appel entre les deux abonnés, validé par des traces réseau

## 2. Architecture

Une seule machine virtuelle Ubuntu 24.04 (IP `192.168.1.20`), sur le domaine de test `ims.mnc001.mcc001.3gppnetwork.org` (MCC 001, MNC 01).

| Composant | Nom DNS | Ports |
|-----------|---------|-------|
| P-CSCF | `pcscf.<domaine>` | SIP 5060 (UDP/TCP), Diameter 3871 |
| I-CSCF | `icscf.<domaine>` | SIP 4060 (UDP/TCP), Diameter 3869 |
| S-CSCF | `scscf.<domaine>` | SIP 6060 (UDP/TCP), Diameter 3870 |
| PyHSS | `hss.<domaine>` | Diameter 3868 (TCP), API HTTP 8080 |

- Trois instances indépendantes issues d'**une seule compilation** de Kamailio 6.1
- HSS assuré par **PyHSS**
- Services de support : **bind9** (DNS), **MariaDB 10.11** (bases des CSCF), **Redis** (PyHSS), **RTPEngine** (relais média)

> **Note :** le TP n'a pas de PCRF. Les interfaces Rx et IPsec sont volontairement désactivées sur le P-CSCF.

## 3. Prérequis

- Ubuntu 24.04 LTS — 4 vCPU, 8 Go RAM, 40 Go disque, IP `192.168.1.20`
- Accès root ou sudo
- Git et outils de compilation (`build-essential`, `bison`, `flex`, `libssl-dev`, etc.)
- Accès réseau pour cloner Kamailio et PyHSS

## 4. Récupérer le dépôt

```
git clone https://github.com/mohameddanfakhapro/ims-kamailio-project.git
cd ims-kamailio-project
```

## 5. Installation

### 5.1 Compilation de Kamailio 6.1

Les modules IMS ne sont pas fournis dans les paquets standards d'Ubuntu : la compilation depuis les sources est nécessaire.

```
cd /usr/local/src
git clone --depth 1 -b 6.1 https://github.com/kamailio/kamailio
cd kamailio

make cfg prefix=/usr/local include_modules="db_mysql cdp cdp_avp ims_auth ims_charging \
ims_dialog ims_icscf ims_ipsec_pcscf ims_isc ims_qos ims_registrar_pcscf ims_registrar_scscf \
ims_usrloc_pcscf ims_usrloc_scscf presence pua xmlrpc tls websocket sctp db_cluster dispatcher \
enum siptrace rtpengine sqlops statistics outbound"

make -j$(nproc) all
make install
```

**Modules essentiels :**

| Module | Rôle |
|--------|------|
| `cdp`, `cdp_avp` | Pile Diameter (dialogue avec le HSS) |
| `ims_icscf` | Sélection du S-CSCF (UAR/LIR) |
| `ims_auth` | Authentification IMS-AKA (MAR) |
| `ims_registrar_scscf`, `ims_usrloc_scscf` | Enregistrement et base de localisation du S-CSCF (SAR) |
| `ims_registrar_pcscf`, `ims_usrloc_pcscf` | Équivalent côté P-CSCF |
| `ims_isc` | Interface vers les serveurs d'application (iFC) |
| `db_mysql` | Accès aux bases MariaDB |

Vérification :

```
kamailio -v
```

Créer l'utilisateur système et les dossiers de PID :

```
useradd -r -s /usr/sbin/nologin kamailio
mkdir -p /var/run/kamailio_pcscf /var/run/kamailio_icscf /var/run/kamailio_scscf
chown -R kamailio:kamailio /var/run/kamailio_*
```

### 5.2 DNS (bind9)

Créer la zone dans `/etc/bind/` avec les enregistrements suivants :

| Nom | Type | Valeur | Rôle |
|-----|------|--------|------|
| `ns` | A | 192.168.1.20 | Serveur de noms de la zone |
| `pcscf` | A | 192.168.1.20 | P-CSCF |
| `_sip._udp.pcscf` / `_sip._tcp.pcscf` | SRV | `0 0 5060 pcscf` | Service SIP du P-CSCF |
| `icscf` | A | 192.168.1.20 | I-CSCF |
| `_sip._udp` / `_sip._tcp` (domaine) | SRV | `0 0 4060 icscf` | Point d'entrée du domaine → I-CSCF |
| `scscf` | A | 192.168.1.20 | S-CSCF |
| `_sip._udp.scscf` / `_sip._tcp.scscf` | SRV | `0 0 6060 scscf` | Service SIP du S-CSCF |
| `hss` | A | 192.168.1.20 | HSS |

- Déclarer la zone en **zone maître** dans `/etc/bind/named.conf.local`.
- Dans `/etc/bind/named.conf.options`, ajouter un redirecteur vers `8.8.8.8` et désactiver la validation DNSSEC (`dnssec-validation no;`), la zone locale n'étant pas signée.

Faire utiliser ce DNS par la machine via `/etc/systemd/resolved.conf.d/ims.conf` :

```ini
[Resolve]
DNS=192.168.1.20
Domains=ims.mnc001.mcc001.3gppnetwork.org
```

Vérification :

```
named-checkzone ims.mnc001.mcc001.3gppnetwork.org /etc/bind/ims.mnc001.mcc001.3gppnetwork.org
```

### 5.3 Bases MariaDB

Créer une base par CSCF : `pcscf`, `icscf`, `scscf`. Importer les scripts SQL fournis avec Kamailio (`utils/kamctl/mysql`), **en commençant toujours par `standard-create.sql`** (table `version` utilisée par tous les modules).

| Base | Scripts SQL importés | Tables obtenues |
|------|----------------------|-----------------|
| `pcscf` | standard, presence, ims_usrloc_pcscf, ims_dialog | 10 tables |
| `scscf` | standard, presence, ims_usrloc_scscf, ims_dialog, ims_charging | 15 tables |
| `icscf` | standard, ims_icscf | 4 tables |

Dans la base `icscf`, déclarer :

- le domaine de confiance (`nds_trusted_domains`) ;
- le S-CSCF disponible (`s_cscf` : id `1`, URI `sip:scscf.ims.mnc001.mcc001.3gppnetwork.org:6060`) ;
- ses capacités (`s_cscf_capabilities` : capacités `0` et `1`).

Créer trois comptes applicatifs (`pcscf`, `scscf`, `icscf`, mot de passe `heslo`) avec uniquement les droits `SELECT, INSERT, UPDATE, DELETE` sur leur propre base.

> Créer les comptes `pcscf` et `scscf` à la fois pour `localhost` **et** `127.0.0.1` : leurs fichiers de configuration se connectent par `127.0.0.1` (TCP et non socket local).

### 5.4 HSS (PyHSS)

```
cd /opt
git clone https://github.com/nickvsnetworking/pyhss
cd pyhss
python3 -m venv .venv
source .venv/bin/activate
pip3 install -r requirements.txt
```

Activer Redis, puis modifier `config.yaml` :

| Paramètre | Valeur |
|-----------|--------|
| `hss.bind_ip` | `["192.168.1.20"]` |
| `hss.OriginHost` | `hss.ims.mnc001.mcc001.3gppnetwork.org` |
| `hss.OriginRealm` | `ims.mnc001.mcc001.3gppnetwork.org` |
| `api.bind_ip` | `0.0.0.0` |

Lancer les trois services, chacun dans son terminal :

```
python3 diameterService.py   # pile Diameter, port 3868
python3 hssService.py        # logique HSS (UAR, MAR, SAR, vecteurs AKA)
python3 apiService.py        # API REST d'administration, port 8080
```

### 5.5 Configuration des trois CSCF

```
cp -r /usr/local/src/kamailio/misc/examples/ims/pcscf /etc/kamailio_pcscf
cp -r /usr/local/src/kamailio/misc/examples/ims/icscf /etc/kamailio_icscf
cp -r /usr/local/src/kamailio/misc/examples/ims/scscf /etc/kamailio_scscf
```

Chaque dossier contient un `kamailio.cfg`, un fichier de paramètres propre à l'instance (`pcscf.cfg`, `icscf.cfg`, `scscf.cfg`) et un fichier XML Diameter (`*.xml`). Renommer les fichiers livrés en `.sample` (six fichiers principaux, plus `dispatcher.list` du P-CSCF et du S-CSCF, et `tls.cfg` du P-CSCF).

**Adaptation de l'adresse IP.** Les exemples utilisent l'adresse fictive `11.22.33.44` :

```
grep -rl 11.22.33.44 /etc/kamailio_*
```

Remplacer par `192.168.1.20` avec `sed`, fichier par fichier, ainsi que `10.4.128.21` dans `pcscf.cfg`. Un dernier `grep` doit revenir vide.

**Désactivation de Rx et IPsec** — dans `pcscf.cfg`, commenter les directives `#!define` :

```
##!define WITH_RX
##!define WITH_RX_REG
##!define WITH_RX_CALL
##!define WITH_IPSEC
```

**Suppression de l'interconnexion du S-CSCF** — dans `dispatcher.list` du S-CSCF, commenter les deux passerelles externes (`sbc-1.ng-voice.com`, `sbc-2.ng-voice.com`) pour éviter des erreurs de résolution DNS au démarrage.

**Paramètres à vérifier :**

| Paramètre | P-CSCF | I-CSCF | S-CSCF |
|-----------|--------|--------|--------|
| `listen` | udp/tcp `192.168.1.20:5060` | udp/tcp `192.168.1.20:4060` | udp/tcp `192.168.1.20:6060` |
| `DB_URL` | `mysql://pcscf:heslo@127.0.0.1/pcscf` | `mysql://icscf:heslo@localhost/icscf` | `mysql://scscf:heslo@127.0.0.1/scscf` |
| FQDN Diameter | `pcscf.ims…` | `icscf.ims…` | `scscf.ims…` |
| Acceptor Diameter | 3871 | 3869 | 3870 |
| Peer Diameter | — | `hss.ims…:3868` | `hss.ims…:3868` |

Test de syntaxe :

```
kamailio -c -f /etc/kamailio_pcscf/kamailio.cfg
```

### 5.6 RTPEngine

```ini
[rtpengine]
interface = 192.168.1.20
listen-ng = 127.0.0.1:2223
port-min = 30000
port-max = 40000
table = -1
```

> L'erreur `FAILED TO CREATE KERNEL TABLE` au démarrage est **attendue** en mode utilisateur (`table = -1`) : elle n'empêche pas le service de fonctionner.

### 5.7 Démarrage des instances

**Méthode simple**, en premier plan, dans l'ordre I-CSCF → S-CSCF → P-CSCF :

```
kamailio -DD -E -u kamailio -g kamailio \
  -f /etc/kamailio_icscf/kamailio.cfg \
  -P /var/run/kamailio_icscf/kamailio_icscf.pid
```

**Fonctionnement durable** : créer l'unité modèle `/etc/systemd/system/kamailio-ims@.service` (`%i` = nom de l'instance) :

```ini
[Unit]
Description=Kamailio IMS instance %i
After=network.target mariadb.service bind9.service redis-server.service

[Service]
Type=simple
User=kamailio
Group=kamailio
RuntimeDirectory=kamailio_%i
ExecStart=/usr/local/sbin/kamailio -DD -E -f /etc/kamailio_%i/kamailio.cfg -P /run/kamailio_%i/kamailio_%i.pid
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

```
systemctl daemon-reload
systemctl enable --now kamailio-ims@icscf
systemctl enable --now kamailio-ims@scscf
systemctl enable --now kamailio-ims@pcscf
```

## 6. Création des abonnés

PyHSS organise les données d'un abonné en quatre objets, créés **dans cet ordre** via l'API REST (requêtes HTTP `PUT` avec `curl`) :

1. **APN** — `internet` (id 1) et `ims` (id 2)
2. **AuC** — clés secrètes de la carte SIM : Ki, OPc, AMF = `8000`, SQN = `1`
3. **Subscriber** — associe l'IMSI à son AuC, à son MSISDN et à ses APN
4. **IMS Subscriber** — profil IMS : MSISDN, `ifc_path: default_ifc.xml` et le S-CSCF attribué

Deux abonnés sont créés, avec les mêmes Ki et OPc de test :

| Abonné | MSISDN | IMSI |
|--------|--------|------|
| Alice | 10001 | 001010000010001 |
| Bob | 10002 | 001010000010002 |

## 7. Configuration des clients SIP

### 7.1 Client n°1 — SIPp (test du défi d'authentification)


#sipp -sf reg401.xml 192.168.1.20:5060 -i 192.168.1.20 -p 5090 -m 1 -trace_msg

Vérification du défi :


#grep "401 Unauthorized" reg401_*_messages.log
#grep "AKAv1-MD5" reg401_*_messages.log
```

> **Limite :** SIPp ne sait pas calculer la réponse IMS-AKA, qui exige d'exécuter Milenage avec Ki et OPc. Il valide donc la chaîne jusqu'au défi 401, mais pas l'enregistrement complet.

### 7.2 Client n°2 — `ims_call.py` (client IMS-AKA en Python)

Ce client reproduit le comportement d'un terminal IMS et de sa carte SIM. Il crée deux agents utilisateurs sur la même machine :

| Agent | IMPI | Port local | Contact |
|-------|------|-----------|---------|
| Alice | `001010000010001@ims…` | 5091 | `sip:001010000010001@192.168.1.20:5091` |
| Bob | `001010000010002@ims…` | 5092 | `sip:001010000010002@192.168.1.20:5092` |

**Déroulé de l'enregistrement IMS-AKA, pour chaque agent :**

1. Envoi d'un `REGISTER` avec un `Authorization` vide
2. À la réception du `401`, décodage du nonce (base64) contenant `RAND` (16 octets) et `AUTN` (16 octets)
3. Exécution de **Milenage** (3GPP TS 35.206) avec Ki et OPc : calcul de AK, déduction du SQN, recalcul du MAC comparé à celui de AUTN (authentification mutuelle), puis calcul de RES, CK et IK
4. Construction de la réponse Digest selon la **RFC 3310** (Digest AKA), le « mot de passe » étant RES en binaire
5. Renvoi du `REGISTER` avec la réponse → le S-CSCF compare RES à XRES et, s'ils sont égaux, répond `200 OK`
6. Mémorisation du `Service-Route` et des `P-Associated-URI`

## 8. Lancer un appel

Une fois les trois CSCF démarrés, PyHSS lancé, RTPEngine actif et les deux abonnés créés :


# python3 scripts/ims_call.py
```

**Déroulement attendu :**

```
Alice ->  INVITE sip:10002@ims.mnc001.mcc001.3gppnetwork.org
Alice <-  SIP/2.0 100 Trying
Bob   <-  INVITE sip:0010100000010002@192.168.1.20:5092
Bob   ->  SIP/2.0 180 Ringing
Alice <-  SIP/2.0 180 Ringing
Bob   ->  SIP/2.0 200 OK
Alice <-  SIP/2.0 200 OK
Alice ->  ACK
Bob   <-  ACK
Alice     appel établi, raccrochage dans 5 s
Alice ->  BYE
Bob   ->  SIP/2.0 200 OK
Alice     OK APPEL TERMINÉ (BYE -> 200 OK)
```

L'`INVITE` traverse le P-CSCF, le S-CSCF d'origine, l'I-CSCF du domaine appelé et le S-CSCF de terminaison avant d'atteindre Bob. Les réponses reviennent par le même chemin, puis `ACK` et `BYE` suivent les `Record-Route`.

## 9. Vérifications et traces

Capture réseau complète (ports SIP et Diameter) :

```
tshark -i any -w reg.pcap -f "port 5060 or port 4060 or port 6060 or port 3868"
```

**Séquences à retrouver :**

- `REGISTER` → `100 Trying` → `REGISTER` vers le S-CSCF → `401 Unauthorized`
- Diameter Cx : User-Authorization Request/Answer (**UAR/UAA**) et Multimedia-Auth Request/Answer (**MAR/MAA**)
- Code `DIAMETER_SUBSEQUENT_REGISTRATION` (2002) dans l'UAA
- Après le second `REGISTER` authentifié : un **SAR** (code 301) puis son **SAA** portant le profil de service

Abonnés enregistrés dans la base du S-CSCF :

```
mysql -e "SELECT impu FROM impu" scscf
```

**Outils :** `tshark`, Wireshark, `sngrep`, `systemctl`, `ss`, `dig`.

## 10. Structure du dépôt

```
ims-kamailio-project/
├── README.md
├── captures/                # captures d'écran, traces .pcap et logs de validation
├── config/                  # fichiers de configuration
│   ├── bind/                # zone DNS du domaine de test
│   ├── kamailio_pcscf/      # kamailio.cfg, pcscf.cfg, pcscf.xml, dispatcher.list
│   ├── kamailio_icscf/      # kamailio.cfg, icscf.cfg, icscf.xml
│   ├── kamailio_scscf/      # kamailio.cfg, scscf.cfg, scscf.xml, dispatcher.list
│   ├── pyhss/               # config.yaml
│   ├── rtpengine/           # rtpengine.conf
│   └── systemd/             # kamailio-ims@.service
└── scripts/
    ├── ims_call.py          # client IMS-AKA (enregistrement + appel)
    └── reg401.xml           # scénario SIPp pour le défi 401
```
