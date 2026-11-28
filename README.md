# ims-kamailio-project
Coeur IMS natif Kamailio ( Laboratoire ESMT Dakar)
## Captures

### 1. Compilation de Kamailio 6.1
<img width="807" height="47" alt="Capture d&#39;écran 2026-11-28 114650" src="https://github.com/user-attachments/assets/1a92a80b-f256-430d-b4d9-b2e36942796e" />


### 2. DNS bind9
![Vérification de la zone](captures/screenshots/02-dns-checkzone.png)
![Résolution des CSCF](captures/screenshots/03-dns-dig.png)

### 3. Bases MariaDB
![Bases et S-CSCF déclaré](captures/screenshots/04-mariadb.png)

### 4. PyHSS
![Configuration](captures/screenshots/05-pyhss-config.png)
![Ports Diameter et API](captures/screenshots/06-pyhss-ports.png)
![API Swagger](captures/screenshots/07-pyhss-swagger.png)

### 5. Configuration des CSCF
![IP et désactivation Rx/IPsec](captures/screenshots/08-cscf-ip-rx-ipsec.png)
![Paramètres clés](captures/screenshots/09-cscf-parametres.png)
![Test de syntaxe](captures/screenshots/10-cscf-syntaxe.png)

### 6. Démarrage
![RTPEngine](captures/screenshots/11-rtpengine.png)
![Sessions Diameter](captures/screenshots/12-diameter-estab.png)
![Services systemd](captures/screenshots/13-systemd.png)
![Ports en écoute](captures/screenshots/14-ports-ecoute.png)

### 7. Test d'enregistrement (SIPp)
![Provisionnement des abonnés](captures/screenshots/15-provisionnement.png)
![Résultat SIPp](captures/screenshots/16-sipp.png)
![Défi 401 AKA](captures/screenshots/17-defi-401.png)
![Séquence REGISTER / UAR / MAR / 401](captures/screenshots/18-tshark-sequence.png)
![Détail de l'UAA](captures/screenshots/18b-uaa.png)
![Diagramme sngrep](captures/screenshots/19-sngrep.png)
![Détail du MAA](captures/screenshots/20-maa.png)

### 8. Enregistrement 200 OK et appel (ims_call.py)
![Sortie du client IMS-AKA](captures/screenshots/21-ims-call.png)
![SAR/SAA](captures/screenshots/22-sar-saa.png)
![Appel dans sngrep](captures/screenshots/23-appel-sngrep.png)
![Abonnés enregistrés](captures/screenshots/24-impu.png)

### 9. Correction des iFC
![iFC avant et après](captures/screenshots/25-ifc.png)
