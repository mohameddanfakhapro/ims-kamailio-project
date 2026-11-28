#!/usr/bin/env python3
"""
ims_call.py - Client IMS-AKA minimal pour le TP IMS Kamailio (ESMT Dakar)

1. Enregistre Alice et Bob : REGISTER -> 401 (defi AKA) -> REGISTER -> 200 OK
   (RES, CK, IK calcules avec Milenage a partir du Ki et de l'OPc, comme une SIM)
2. Appel Alice -> Bob : INVITE -> 180 -> 200 -> ACK -> BYE -> 200

Usage :  python3 ims_call.py              (appelle Bob sur son IMPU MSISDN)
         python3 ims_call.py <uri>         (force l'URI appelee)
"""
import base64
import hashlib
import os
import queue
import re
import socket
import sys
import threading
import time

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

# ------------------------------------------------------------------ parametres
PCSCF_IP = "192.168.1.20"
PCSCF_PORT = 5060
LOCAL_IP = "192.168.1.20"
DOMAIN = "ims.mnc001.mcc001.3gppnetwork.org"
CALL_DURATION = 5  # secondes entre le 200 OK et le BYE

USERS = {
    "Alice": {"imsi": "001010000010001", "msisdn": "10001", "port": 5091,
              "ki": "5BAD8598D1F631E3ED76F9333B8AA26F",
              "opc": "BA5205DDC6FCA1DF6B83A1CC69859514"},
    "Bob": {"imsi": "001010000010002", "msisdn": "10002", "port": 5092,
            "ki": "5BAD8598D1F631E3ED76F9333B8AA26F",
            "opc": "BA5205DDC6FCA1DF6B83A1CC69859514"},
}

# ------------------------------------------------------------------ Milenage (3GPP TS 35.206)


def _aes(key, block):
    enc = Cipher(algorithms.AES(key), modes.ECB()).encryptor()
    return enc.update(block) + enc.finalize()


def _xor(a, b):
    return bytes(x ^ y for x, y in zip(a, b))


def _rot(x, nbytes):
    return x[nbytes:] + x[:nbytes]


def _c(n):
    return bytes(15) + bytes([n])


def milenage_ue(ki, opc, rand, autn):
    """Cote UE : renvoie RES, CK, IK, SQN et le resultat du controle du MAC reseau."""
    temp = _aes(ki, _xor(rand, opc))

    def out(r, cst):
        return _xor(_aes(ki, _xor(_rot(_xor(temp, opc), r), cst)), opc)

    out2 = out(0, _c(1))
    res, ak = out2[8:16], out2[0:6]
    ck = out(4, _c(2))
    ik = out(8, _c(4))
    sqn = _xor(autn[0:6], ak)
    amf, mac = autn[6:8], autn[8:16]
    in1 = sqn + amf + sqn + amf
    out1 = _xor(_aes(ki, _xor(temp, _rot(_xor(in1, opc), 8))), opc)
    return res, ck, ik, sqn, out1[0:8] == mac


# ------------------------------------------------------------------ outils SIP
COMPACT = {"v": "via", "f": "from", "t": "to", "i": "call-id", "m": "contact",
           "l": "content-length", "c": "content-type", "k": "supported"}
PRINT_LOCK = threading.Lock()


def log(who, arrow, text):
    with PRINT_LOCK:
        print(f"{time.strftime('%H:%M:%S')}  {who:<5} {arrow} {text}", flush=True)


def md5(data):
    return hashlib.md5(data).hexdigest()


def new_branch():
    return "z9hG4bK" + os.urandom(6).hex()


def new_tag():
    return os.urandom(4).hex()


def split_uris(values):
    """Decoupe des en-tetes du type '<a>, <b>' en liste ['<a>', '<b>']."""
    out = []
    for v in values:
        depth, cur = 0, ""
        for ch in v:
            if ch == "<":
                depth += 1
            elif ch == ">":
                depth -= 1
            if ch == "," and depth == 0:
                out.append(cur.strip())
                cur = ""
            else:
                cur += ch
        if cur.strip():
            out.append(cur.strip())
    return out


def bare_uri(value):
    m = re.search(r"<([^>]+)>", value)
    return m.group(1) if m else value.split(";")[0].strip()


class SipMessage:
    def __init__(self, raw, addr):
        self.addr = addr
        head, _, self.body = raw.partition("\r\n\r\n")
        lines = head.split("\r\n")
        self.first = lines[0]
        self.headers = []  # (nom en minuscules, valeur) dans l'ordre
        for line in lines[1:]:
            if line[:1] in (" ", "\t") and self.headers:
                n, v = self.headers[-1]
                self.headers[-1] = (n, v + " " + line.strip())
                continue
            name, _, value = line.partition(":")
            name = name.strip().lower()
            self.headers.append((COMPACT.get(name, name), value.strip()))
        self.is_request = not self.first.startswith("SIP/2.0")
        if self.is_request:
            self.method = self.first.split()[0]
            self.code = None
        else:
            self.code = int(self.first.split()[1])
            self.method = None
        cseq = self.get("cseq").split()
        self.cseq_num = int(cseq[0]) if cseq else 0
        self.cseq_method = cseq[1] if len(cseq) > 1 else ""

    def get(self, name):
        for n, v in self.headers:
            if n == name:
                return v
        return ""

    def get_all(self, name):
        return [v for n, v in self.headers if n == name]


def parse_digest(value):
    params = {}
    for k, v in re.findall(r'(\w[\w-]*)=("[^"]*"|[^,\s]+)', value):
        params[k.lower()] = v.strip('"')
    return params


def build(first, headers, body=""):
    lines = [first] + headers
    lines.append(f"Content-Length: {len(body.encode())}")
    return "\r\n".join(lines) + "\r\n\r\n" + body


def sdp(port):
    return ("v=0\r\n"
            f"o=- {int(time.time())} 1 IN IP4 {LOCAL_IP}\r\n"
            "s=TP IMS ESMT\r\n"
            f"c=IN IP4 {LOCAL_IP}\r\n"
            "t=0 0\r\n"
            f"m=audio {port} RTP/AVP 8 0\r\n"
            "a=rtpmap:8 PCMA/8000\r\n"
            "a=rtpmap:0 PCMU/8000\r\n"
            "a=sendrecv\r\n")


ALLOW = "Allow: INVITE, ACK, CANCEL, BYE, OPTIONS, NOTIFY, MESSAGE, UPDATE"

# ------------------------------------------------------------------ agent utilisateur


class UA:
    def __init__(self, name, cfg):
        self.name = name
        self.imsi = cfg["imsi"]
        self.msisdn = cfg["msisdn"]
        self.port = cfg["port"]
        self.ki = bytes.fromhex(cfg["ki"])
        self.opc = bytes.fromhex(cfg["opc"])
        self.impi = f"{self.imsi}@{DOMAIN}"
        self.impu = f"sip:{self.imsi}@{DOMAIN}"
        self.contact = f"<sip:{self.imsi}@{LOCAL_IP}:{self.port}>"
        self.service_route = []
        self.associated = []
        self.inbox = queue.Queue()
        self.sent_responses = {}
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((LOCAL_IP, self.port))
        threading.Thread(target=self._rx, daemon=True).start()

    # --- reseau
    def send(self, text, addr=None):
        self.sock.sendto(text.encode(), addr or (PCSCF_IP, PCSCF_PORT))
        log(self.name, "->", text.split("\r\n", 1)[0])

    def _rx(self):
        while True:
            data, addr = self.sock.recvfrom(65535)
            msg = SipMessage(data.decode(errors="replace"), addr)
            log(self.name, "<-", msg.first)
            if msg.is_request:
                self.on_request(msg)
            else:
                self.inbox.put(msg)

    def wait_final(self, method, cseq, timeout=30):
        end = time.time() + timeout
        while time.time() < end:
            try:
                msg = self.inbox.get(timeout=max(0.1, end - time.time()))
            except queue.Empty:
                break
            if msg.cseq_method == method and msg.cseq_num == cseq and msg.code >= 200:
                return msg
        return None

    # --- reponses (cote appele)
    def respond(self, req, code, reason, extra=None, body="", to_tag=None):
        h = [f"Via: {v}" for v in req.get_all("via")]
        if req.method == "INVITE" and code > 100:
            h += [f"Record-Route: {r}" for r in req.get_all("record-route")]
        to = req.get("to")
        if to_tag and ";tag=" not in to:
            to += f";tag={to_tag}"
        h += [f"From: {req.get('from')}", f"To: {to}",
              f"Call-ID: {req.get('call-id')}", f"CSeq: {req.get('cseq')}"]
        h += extra or []
        msg = build(f"SIP/2.0 {code} {reason}", h, body)
        self.sock.sendto(msg.encode(), req.addr)
        log(self.name, "->", f"SIP/2.0 {code} {reason}")
        return msg

    def on_request(self, req):
        key = (req.get("call-id"), req.cseq_num, req.method)
        if key in self.sent_responses:  # retransmission
            self.sock.sendto(self.sent_responses[key].encode(), req.addr)
            return
        if req.method == "INVITE":
            threading.Thread(target=self._answer, args=(req, key), daemon=True).start()
        elif req.method == "ACK":
            log(self.name, "  ", "ACK recu : appel etabli")
        elif req.method == "BYE":
            self.sent_responses[key] = self.respond(req, 200, "OK")
            log(self.name, "  ", "BYE recu : appel termine")
        else:  # OPTIONS, NOTIFY, MESSAGE...
            self.sent_responses[key] = self.respond(req, 200, "OK")

    def _answer(self, req, key):
        tag = new_tag()
        self.sent_responses[key] = self.respond(
            req, 180, "Ringing", [f"Contact: {self.contact}"], to_tag=tag)
        time.sleep(1)
        self.sent_responses[key] = self.respond(
            req, 200, "OK",
            [f"Contact: {self.contact}", ALLOW, "Content-Type: application/sdp"],
            body=sdp(40002), to_tag=tag)

    # --- enregistrement IMS-AKA
    def _register_msg(self, call_id, from_tag, cseq, auth):
        h = [f"Via: SIP/2.0/UDP {LOCAL_IP}:{self.port};branch={new_branch()};rport",
             "Max-Forwards: 70",
             f"From: <{self.impu}>;tag={from_tag}",
             f"To: <{self.impu}>",
             f"Call-ID: {call_id}",
             f"CSeq: {cseq} REGISTER",
             f"Contact: {self.contact};expires=600",
             "Expires: 600",
             "Supported: path",
             ALLOW,
             f"Authorization: {auth}",
             "User-Agent: ESMT-TP-IMS-AKA"]
        return build(f"REGISTER sip:{DOMAIN} SIP/2.0", h)

    def register(self):
        call_id = f"{os.urandom(8).hex()}@{LOCAL_IP}"
        from_tag = new_tag()
        cseq = 1
        auth = (f'Digest username="{self.impi}",realm="{DOMAIN}",nonce="",'
                f'uri="sip:{DOMAIN}",response=""')
        n401 = 0
        while True:
            self.send(self._register_msg(call_id, from_tag, cseq, auth))
            resp = self.wait_final("REGISTER", cseq, timeout=15)
            if resp is None:
                log(self.name, "!!", "pas de reponse au REGISTER")
                return False
            if resp.code == 200:
                self.service_route = split_uris(resp.get_all("service-route"))
                self.associated = [bare_uri(u) for u in split_uris(resp.get_all("p-associated-uri"))]
                log(self.name, "OK", "ENREGISTRE (200 OK)")
                log(self.name, "  ", f"Service-Route    : {', '.join(self.service_route)}")
                log(self.name, "  ", f"P-Associated-URI : {', '.join(self.associated)}")
                return True
            if resp.code != 401 or n401 >= 3:
                log(self.name, "!!", f"echec de l'enregistrement : {resp.first}")
                return False
            n401 += 1
            chal = parse_digest(resp.get("www-authenticate"))
            nonce = chal["nonce"]
            raw = base64.b64decode(nonce)
            rand, autn = raw[:16], raw[16:32]
            res, ck, ik, sqn, mac_ok = milenage_ue(self.ki, self.opc, rand, autn)
            log(self.name, "  ", f"RAND={rand.hex()}  SQN={sqn.hex()}")
            log(self.name, "  ", f"MAC reseau {'VALIDE' if mac_ok else 'INVALIDE (Ki/OPc ?)'}")
            log(self.name, "  ", f"RES={res.hex()}  CK={ck.hex()}  IK={ik.hex()}")
            # RFC 3310 : le mot de passe Digest est RES en binaire.
            # Un nouveau 401 = nouveau defi (vecteur expire) : on recalcule.
            password = res
            realm = chal.get("realm", DOMAIN)
            uri = f"sip:{DOMAIN}"
            ha1 = md5(f"{self.impi}:{realm}:".encode() + password)
            ha2 = md5(f"REGISTER:{uri}".encode())
            qops = [q.strip() for q in chal.get("qop", "").split(",") if q.strip()]
            auth = (f'Digest username="{self.impi}",realm="{realm}",nonce="{nonce}",'
                    f'uri="{uri}",algorithm=AKAv1-MD5')
            if "auth" in qops:
                cnonce, nc = os.urandom(8).hex(), "00000001"
                response = md5(f"{ha1}:{nonce}:{nc}:{cnonce}:auth:{ha2}".encode())
                auth += f',qop=auth,nc={nc},cnonce="{cnonce}"'
            else:
                response = md5(f"{ha1}:{nonce}:{ha2}".encode())
            auth += f',response="{response}"'
            if "opaque" in chal:
                auth += f',opaque="{chal["opaque"]}"'
            cseq += 1

    # --- appel sortant
    def call(self, target):
        call_id = f"{os.urandom(8).hex()}@{LOCAL_IP}"
        from_tag = new_tag()
        branch = new_branch()
        routes = [f"<sip:{PCSCF_IP}:{PCSCF_PORT};lr>"] + self.service_route
        body = sdp(40000)
        h = [f"Via: SIP/2.0/UDP {LOCAL_IP}:{self.port};branch={branch};rport",
             "Max-Forwards: 70"]
        h += [f"Route: {r}" for r in routes]
        h += [f"From: <{self.impu}>;tag={from_tag}",
              f"To: <{target}>",
              f"Call-ID: {call_id}",
              "CSeq: 1 INVITE",
              f"Contact: {self.contact}",
              f"P-Preferred-Identity: <{self.impu}>",
              ALLOW,
              "Content-Type: application/sdp"]
        self.send(build(f"INVITE {target} SIP/2.0", h, body))
        resp = self.wait_final("INVITE", 1, timeout=60)
        if resp is None:
            log(self.name, "!!", "pas de reponse finale a l'INVITE")
            return False
        if resp.code >= 300:
            ack = [f"Via: SIP/2.0/UDP {LOCAL_IP}:{self.port};branch={branch};rport",
                   "Max-Forwards: 70"] + [f"Route: {r}" for r in routes]
            ack += [f"From: <{self.impu}>;tag={from_tag}", f"To: {resp.get('to')}",
                    f"Call-ID: {call_id}", "CSeq: 1 ACK"]
            self.send(build(f"ACK {target} SIP/2.0", ack))
            log(self.name, "!!", f"appel refuse : {resp.first}")
            return False

        # 200 OK : dialogue etabli
        to = resp.get("to")
        remote = bare_uri(resp.get("contact"))
        route_set = list(reversed(split_uris(resp.get_all("record-route"))))

        def in_dialog(method, cseq):
            hh = [f"Via: SIP/2.0/UDP {LOCAL_IP}:{self.port};branch={new_branch()};rport",
                  "Max-Forwards: 70"] + [f"Route: {r}" for r in route_set]
            hh += [f"From: <{self.impu}>;tag={from_tag}", f"To: {to}",
                   f"Call-ID: {call_id}", f"CSeq: {cseq} {method}"]
            return build(f"{method} {remote} SIP/2.0", hh)

        self.send(in_dialog("ACK", 1))
        log(self.name, "  ", f"appel etabli, raccrochage dans {CALL_DURATION} s")
        time.sleep(CALL_DURATION)
        self.send(in_dialog("BYE", 2))
        resp = self.wait_final("BYE", 2, timeout=15)
        if resp is not None and resp.code == 200:
            log(self.name, "OK", "APPEL TERMINE (BYE -> 200 OK)")
            return True
        log(self.name, "!!", "pas de 200 OK au BYE")
        return False


# ------------------------------------------------------------------ programme principal


def main():
    alice = UA("Alice", USERS["Alice"])
    bob = UA("Bob", USERS["Bob"])

    print("=== 1. Enregistrement de Bob ===")
    if not bob.register():
        sys.exit(1)
    print("\n=== 2. Enregistrement d'Alice ===")
    if not alice.register():
        sys.exit(1)

    if len(sys.argv) > 1:
        target = sys.argv[1]
    else:
        candidates = [u for u in bob.associated if u.startswith(f"sip:{bob.msisdn}@")]
        target = candidates[0] if candidates else bob.impu
    print(f"\n=== 3. Appel Alice -> Bob ({target}) ===")
    ok = alice.call(target)
    time.sleep(1)
    print("\n=== RESULTAT :", "SUCCES" if ok else "ECHEC", "===")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
