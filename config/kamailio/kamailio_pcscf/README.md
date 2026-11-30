# Kamailio - Proxy-CSCF Example Configuration File

Project Website:

  * https://www.kamailio.org

## Database Structure

The necessary Database files for the Proxy-CSCF can be found in the utils/kamctl/mysql/ folder.

The following tables (or files) are required:

  * ims_dialog-create.sql
  * ims_usrloc_pcscf-create.sql
  * presence-create.sql
  * standard-create.sql

### Correctif : 477 sur l'INVITE
Cause : `udp_mtu = 1300` et `udp_mtu_try_proto = TCP`. L'INVITE dépasse 1300 octets
et bascule en TCP, mais l'UE n'écoute qu'en UDP (connexion refusée, 477/TM).
Correctif : `udp_mtu = 1800` et `udp_mtu_try_proto = UDP`, puis
`systemctl restart kamailio-ims@pcscf.service`.
