# Captive-portal DNS: answers every A query with the access point's IP so
# phones/laptops open the setup page automatically.
import socket

from .compat import asyncio


def build_reply(query, ip):
    """Return a DNS response for `query` (bytes) or None if unparsable."""
    if len(query) < 12:
        return None
    # Walk the question name to find QTYPE.
    i = 12
    try:
        while query[i]:
            i += query[i] + 1
        qend = i + 5  # zero byte + QTYPE(2) + QCLASS(2)
        qtype = (query[i + 1] << 8) | query[i + 2]
    except IndexError:
        return None
    question = query[12:qend]
    header = bytearray(query[:2])
    header += b"\x81\x80"  # standard response, recursion available, no error
    answer = b""
    if qtype in (1, 255):  # A or ANY
        header += b"\x00\x01\x00\x01\x00\x00\x00\x00"
        answer = b"\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x3c\x00\x04" + bytes(
            int(p) for p in ip.split(".")
        )
    else:  # AAAA etc: empty answer so clients fall back to IPv4 quickly
        header += b"\x00\x01\x00\x00\x00\x00\x00\x00"
    return bytes(header) + question + answer


class CaptiveDNS:
    def __init__(self, ip, port=53):
        self.ip = ip
        self.port = port
        self.sock = None
        self.running = False

    async def run(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(socket.getaddrinfo("0.0.0.0", self.port)[0][-1])
        s.setblocking(False)
        self.sock = s
        self.running = True
        print("dns: captive DNS on port", self.port, "->", self.ip)
        try:
            while self.running:
                try:
                    data, addr = s.recvfrom(512)
                except OSError:
                    await asyncio.sleep(0.05)
                    continue
                reply = build_reply(data, self.ip)
                if reply:
                    try:
                        s.sendto(reply, addr)
                    except OSError:
                        pass
        finally:
            s.close()
            self.sock = None

    def stop(self):
        self.running = False
