# ims-kamailio-project
Coeur IMS natif Kamailio ( Laboratoire ESMT Dakar) de Mohamed Danfakha

## Commandes de verification et capture de validation

### 1. Compilation de Kamailio 6.1
kamailio -v

<img width="807" height="47" alt="Capture d&#39;écran 2026-11-28 114650" src="https://github.com/user-attachments/assets/1a92a80b-f256-430d-b4d9-b2e36942796e" />



### 2. DNS bind9
Vérification du fichier de zone :
named-checkzone ims.mnc001.mcc001.3gppnetwork.org /etc/bind/ims.mnc001.mcc001.3gppnetwork.org

<img width="795" height="96" alt="image" src="https://github.com/user-attachments/assets/cc2fcb82-9c6f-452b-82a2-cf4a1b9fa946" />

dig +short scscf.ims.mnc001.mcc001.3gppnetwork.org
dig +short SRV _sip._udp.ims.mnc001.mcc001.3gppnetwork.org

<img width="816" height="132" alt="Capture d&#39;écran 2026-11-28 115318" src="https://github.com/user-attachments/assets/30fc5a7c-9972-49bb-8f0d-2c211e6719c4" />

Le nom du S-CSCF se résout en `192.168.1.20`. L'enregistrement SRV
 `_sip._udp` du domaine pointe vers l'**I-CSCF sur le port 4060** : c'est grâce
 à lui que le P-CSCF trouve le point d'entrée du réseau nominal de l'abonné.

### 3. Bases MariaDB

mysql -e "SHOW DATABASES"
mysql -e "SHOW TABLES" icscf
mysql -u icscf -pheslo -e "SELECT * FROM s_cscf" icscf

<img width="948" height="552" alt="image" src="https://github.com/user-attachments/assets/f75bd399-080b-4f2a-aeac-ab4668ddda27" />


Les trois bases `pcscf`, `icscf` et `scscf` sont créées. La table `s_cscf` de
> l'I-CSCF déclare le S-CSCF du TP (`sip:scscf.ims.mnc001.mcc001.3gppnetwork.org:6060`),
> et `s_cscf_capabilities` lui associe les capacités 0 et 1.

### 4. PyHSS



<img width="825" height="165" alt="Capture d&#39;écran 2026-11-28 121042" src="https://github.com/user-attachments/assets/31363364-ca0a-4146-a17f-1fdb74a32417" />

Ports en écoute :

ss -ltnp | grep 3868
ss -ltnp | grep 8080

<img width="807" height="140" alt="Capture d&#39;écran 2026-11-28 121915" src="https://github.com/user-attachments/assets/4bb405c3-b3ee-4f3f-b40b-e02a2e5fffd7" />

Interface web : `http://192.168.1.20:8080/docs/`

<img width="890" height="817" alt="Capture d&#39;écran 2026-11-28 122032" src="https://github.com/user-attachments/assets/d9ff24af-2024-47e5-b1af-9b70e910d2c4" />



### 5. Configuration des CSCF

Désactivation de Rx et IPsec sur le P-CSCF :
grep -nE '^##?!define WITH_(RX|IPSEC)' /etc/kamailio_pcscf/pcscf.cfg

<img width="803" height="132" alt="Capture d&#39;écran 2026-11-28 122425" src="https://github.com/user-attachments/assets/819e6891-9ba9-429a-aee9-d870db71965f" />

Test de syntaxe :

kamailio -c -f /etc/kamailio_pcscf/kamailio.cfg

<img width="813" height="311" alt="Capture d&#39;écran 2026-11-28 123634" src="https://github.com/user-attachments/assets/95b985c3-f9d7-4de7-af16-c42e0594e61e" />

La configuration du P-CSCF est valide (`config file ok`) : il écoutera en
 UDP et en TCP sur `192.168.1.20:5060`, avec l'alias `pcscf.ims.mnc001.mcc001.3gppnetwork.org`. Le même test a été fait pour
 l'I-CSCF et le S-CSCF.


### 6. Démarrage

Commande :

systemctl status kamailio-ims@scscf
Les trois CSCF tournent comme services systemd à partir d'une seule unité
modèle `kamailio-ims@.service` (`@icscf`, `@scscf`, `@pcscf`). Ils sont
 `enabled`, donc démarrés automatiquement au boot.

<img width="892" height="755" alt="Capture d&#39;écran 2026-11-28 133258" src="https://github.com/user-attachments/assets/a94f8cc9-1918-4fad-8254-4b355b8462c4" />



<img width="865" height="127" alt="Capture d&#39;écran 2026-11-28 132958" src="https://github.com/user-attachments/assets/32b000b5-1f67-4e97-8e0e-b25ea109a0d2" />



### 7. Test d'enregistrement (SIPp)

Commande :

sipp -sf reg401.xml 192.168.1.20:5060 -i 192.168.1.20 -p 5090 -m 1 -trace_msg

Vérification du défi :


grep "401 Unauthorized" reg401_*_messages.log
grep "AKAv1-MD5" reg401_*_messages.log


<img width="902" height="615" alt="Capture d&#39;écran 2026-11-28 133638" src="https://github.com/user-attachments/assets/1513b28d-1345-4fd6-8411-2e0e3bd62fe6" />

<img width="882" height="212" alt="Capture d&#39;écran 2026-11-28 133713" src="https://github.com/user-attachments/assets/237710a1-7ecc-480b-a6f4-d3706906b06f" />

<img width="1852" height="273" alt="Capture d&#39;écran 2026-11-28 133914" src="https://github.com/user-attachments/assets/3ed3a5ae-b922-4758-838b-04763c5ffcc8" />




### 8. Enregistrement 200 OK et appel (ims_call.py)
Commande :

python3 ims_call.py


Le client `ims_call.py` joue le rôle de la carte SIM. À la réception du 401,
 il extrait RAND et AUTN du `nonce`, vérifie le MAC du réseau
 (`MAC reseau VALIDE` : le réseau est authentifié), puis calcule RES, CK et IK
 avec l'algorithme **Milenage** à partir du Ki et de l'OPc. Il renvoie le
 REGISTER avec la réponse Digest calculée sur RES, et le S-CSCF répond
 **200 OK** : l'abonné est enregistré. Le 200 OK contient le `Service-Route`
 (le S-CSCF qui servira l'abonné) et les `P-Associated-URI` (ses identités
 publiques : `sip:10002@…`, `tel:10002`, `sip:001010000010002@…`).

<img width="1855" height="317" alt="Capture d&#39;écran 2026-11-28 140030" src="https://github.com/user-attachments/assets/44906bb4-ef5e-463b-86a5-1856b4a802dd" />



