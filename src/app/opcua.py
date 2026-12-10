# Minimal OPC UA server (UA-TCP binary, SecurityPolicy None) for MicroPython.
#
# Services: FindServers, GetEndpoints, Create/Activate/CloseSession, Browse,
# BrowseNext, TranslateBrowsePathsToNodeIds, Read, Write and subscriptions
# (Create/Modify/DeleteSubscriptions, SetPublishingMode,
# Create/DeleteMonitoredItems, Publish). Enough for UaExpert, asyncua,
# Node-RED, Ignition and most SCADA/PLC clients.
#
# Address space (namespace 1, "urn:campoalegro:campo-controller"):
#   Objects/CampoController/Outputs/Relay1..4          Boolean  read/write
#     (Output1..12 on the GIGA: one node per output of the board)
#   Objects/CampoController/Inputs/Input1..8           Boolean  read (1..12 on the GIGA)
#   Objects/CampoController/Inputs/Input1..8_Voltage   Float    read (volts)
#   Objects/CampoController/UserButton                 Boolean  read
#   Objects/CampoController/Uptime                     UInt32   read (seconds)
#   Objects/CampoController/Model                      String   read (board model)
import struct

from .compat import asyncio, ticks_ms, ticks_diff, unix_time
from .hw import NUM_RELAYS, NUM_INPUTS
from .boards import BOARD, output_word

NS_URI = "urn:campoalegro:campo-controller"
POLICY_NONE = "http://opcfoundation.org/UA/SecurityPolicy#None"
TRANSPORT = "http://opcfoundation.org/UA-Profile/Transport/uatcp-uasc-uabinary"
RECV_BUF = 65536
MAX_MSG = 1 << 20

# --- status codes ---------------------------------------------------------
GOOD = 0
BAD_DECODING = 0x80070000
BAD_TIMEOUT = 0x800A0000
BAD_SERVICE_UNSUPPORTED = 0x800B0000
BAD_NOTHING_TO_DO = 0x800F0000
BAD_USER_ACCESS_DENIED = 0x801F0000
BAD_IDENTITY_TOKEN_INVALID = 0x80200000
BAD_IDENTITY_TOKEN_REJECTED = 0x80210000
BAD_SESSION_ID_INVALID = 0x80250000
BAD_SESSION_NOT_ACTIVATED = 0x80270000
BAD_SUBSCRIPTION_ID_INVALID = 0x80280000
BAD_NODE_ID_UNKNOWN = 0x80340000
BAD_ATTRIBUTE_ID_INVALID = 0x80350000
BAD_NOT_WRITABLE = 0x803B0000
BAD_MONITORED_ITEM_ID_INVALID = 0x80420000
BAD_TOO_MANY_SESSIONS = 0x80560000
BAD_NO_MATCH = 0x806F0000
BAD_TYPE_MISMATCH = 0x80740000
BAD_TOO_MANY_PUBLISH = 0x80780000
BAD_NO_SUBSCRIPTION = 0x80790000
BAD_MESSAGE_NOT_AVAILABLE = 0x807B0000
BAD_SECURITY_POLICY_REJECTED = 0x80550000

# --- well-known ids -------------------------------------------------------
REF = 31
HIERARCHICAL = 33
HAS_CHILD = 34
ORGANIZES = 35
NON_HIERARCHICAL = 32
AGGREGATES = 44
HAS_PROPERTY = 46
HAS_COMPONENT = 47
HAS_TYPEDEF = 40
SUBTYPES = {
    REF: None,  # None = everything
    HIERARCHICAL: (HIERARCHICAL, HAS_CHILD, ORGANIZES, AGGREGATES, HAS_PROPERTY, HAS_COMPONENT),
    HAS_CHILD: (HAS_CHILD, AGGREGATES, HAS_PROPERTY, HAS_COMPONENT),
    AGGREGATES: (AGGREGATES, HAS_PROPERTY, HAS_COMPONENT),
    NON_HIERARCHICAL: (NON_HIERARCHICAL, HAS_TYPEDEF),
}
FOLDER_TYPE = (0, 61)
BASE_OBJECT_TYPE = (0, 58)
BASE_VAR_TYPE = (0, 63)
PROPERTY_TYPE = (0, 68)

# Variant type ids
V_BOOL, V_BYTE, V_INT32, V_UINT32, V_FLOAT, V_DOUBLE, V_STRING, V_DATETIME = 1, 3, 6, 7, 10, 11, 12, 13
V_NODEID, V_QNAME, V_LTEXT, V_EXTOBJ = 17, 20, 21, 22
DATATYPE_OF = {V_BOOL: 1, V_BYTE: 3, V_INT32: 6, V_UINT32: 7, V_FLOAT: 10, V_DOUBLE: 11, V_STRING: 12, V_DATETIME: 13}

# NodeClass
OBJECT, VARIABLE = 1, 2


def now_dt():
    """OPC UA DateTime: 100 ns ticks since 1601-01-01."""
    return int((unix_time() + 11644473600) * 10000000)


# ===========================================================================
# Binary encoding
# ===========================================================================
class Enc:
    def __init__(self):
        self.b = bytearray()

    def raw(self, data):
        self.b += data

    def u8(self, v):
        self.b.append(v & 0xFF)

    def boolean(self, v):
        self.b.append(1 if v else 0)

    def u16(self, v):
        self.b += struct.pack("<H", v)

    def i32(self, v):
        self.b += struct.pack("<i", v)

    def u32(self, v):
        self.b += struct.pack("<I", v)

    def i64(self, v):
        self.b += struct.pack("<q", v)

    def f32(self, v):
        self.b += struct.pack("<f", v)

    def f64(self, v):
        self.b += struct.pack("<d", v)

    def string(self, s):
        if s is None:
            self.i32(-1)
            return
        if isinstance(s, str):
            s = s.encode()
        self.i32(len(s))
        self.b += s

    bytestring = string

    def nodeid(self, n):
        ns, ident = n
        if isinstance(ident, int):
            if ns == 0 and ident <= 0xFF:
                self.u8(0)
                self.u8(ident)
            elif ns <= 0xFF and ident <= 0xFFFF:
                self.u8(1)
                self.u8(ns)
                self.u16(ident)
            else:
                self.u8(2)
                self.u16(ns)
                self.u32(ident)
        else:
            self.u8(3)
            self.u16(ns)
            self.string(ident)

    def qname(self, ns, name):
        self.u16(ns)
        self.string(name)

    def ltext(self, text):
        if text is None:
            self.u8(0)
        else:
            self.u8(2)
            self.string(text)

    def ext_none(self):
        self.raw(b"\x00\x00\x00")

    def ext(self, type_id, body):
        self.nodeid((0, type_id))
        self.u8(1)
        self.bytestring(body)

    def array(self, items, fn):
        if items is None:
            self.i32(-1)
            return
        self.i32(len(items))
        for it in items:
            fn(it)

    def statuses(self, codes):
        self.array(codes, self.u32)

    def empty_diag(self):
        self.i32(0)  # DiagnosticInfo[] of length 0

    def variant(self, vtype, value):
        if vtype is None or value is None:
            self.u8(0)
            return
        if isinstance(value, list):
            self.u8(vtype | 0x80)
            self.i32(len(value))
            for v in value:
                self._scalar(vtype, v)
        else:
            self.u8(vtype)
            self._scalar(vtype, value)

    def _scalar(self, t, v):
        if t == V_BOOL:
            self.boolean(v)
        elif t == V_BYTE:
            self.u8(v)
        elif t == V_INT32:
            self.i32(v)
        elif t == V_UINT32:
            self.u32(v)
        elif t == V_FLOAT:
            self.f32(v)
        elif t == V_DOUBLE:
            self.f64(v)
        elif t == V_STRING:
            self.string(v)
        elif t == V_DATETIME:
            self.i64(v)
        elif t == V_NODEID:
            self.nodeid(v)
        elif t == V_QNAME:
            self.qname(v[0], v[1])
        elif t == V_LTEXT:
            self.ltext(v)
        elif t == V_EXTOBJ:
            self.ext(v[0], v[1])
        else:
            raise ValueError("variant type %d" % t)

    def datavalue(self, vtype=None, value=None, status=GOOD, ts=None):
        mask = 0
        if vtype is not None and value is not None:
            mask |= 0x01
        if status:
            mask |= 0x02
        if ts:
            mask |= 0x04 | 0x08  # source + server timestamp
        self.u8(mask)
        if mask & 0x01:
            self.variant(vtype, value)
        if mask & 0x02:
            self.u32(status)
        if ts:
            self.i64(ts)
            self.i64(ts)

    def response_header(self, handle, status=GOOD):
        self.i64(now_dt())
        self.u32(handle)
        self.u32(status)
        self.u8(0)  # DiagnosticInfo: empty
        self.i32(-1)  # StringTable
        self.ext_none()


class Dec:
    def __init__(self, data, pos=0):
        self.d = data
        self.p = pos

    def _take(self, fmt, n):
        v = struct.unpack_from(fmt, self.d, self.p)[0]
        self.p += n
        return v

    def u8(self):
        v = self.d[self.p]
        self.p += 1
        return v

    def boolean(self):
        return self.u8() != 0

    def u16(self):
        return self._take("<H", 2)

    def i32(self):
        return self._take("<i", 4)

    def u32(self):
        return self._take("<I", 4)

    def i64(self):
        return self._take("<q", 8)

    def f32(self):
        return self._take("<f", 4)

    def f64(self):
        return self._take("<d", 8)

    def bytestring(self):
        n = self.i32()
        if n < 0:
            return None
        v = bytes(self.d[self.p : self.p + n])
        self.p += n
        return v

    def string(self):
        v = self.bytestring()
        return None if v is None else v.decode("utf-8", "ignore")

    def nodeid(self):
        enc = self.u8()
        kind = enc & 0x3F
        if kind == 0:
            n = (0, self.u8())
        elif kind == 1:
            n = (self.u8(), self.u16())
        elif kind == 2:
            n = (self.u16(), self.u32())
        elif kind == 3:
            n = (self.u16(), self.string())
        elif kind == 4:
            ns = self.u16()
            n = (ns, b"g" + bytes(self.d[self.p : self.p + 16]))
            self.p += 16
        elif kind == 5:
            ns = self.u16()
            n = (ns, b"b" + (self.bytestring() or b""))
        else:
            raise ValueError("nodeid encoding %d" % enc)
        if enc & 0x80:  # ExpandedNodeId namespace uri
            self.string()
        if enc & 0x40:  # server index
            self.u32()
        return n

    def qname(self):
        return (self.u16(), self.string())

    def ltext(self):
        m = self.u8()
        loc = self.string() if m & 1 else None
        txt = self.string() if m & 2 else None
        return txt

    def ext(self):
        """Returns (type_id, body bytes or None)."""
        t = self.nodeid()
        enc = self.u8()
        body = None
        if enc in (1, 2):
            body = self.bytestring()
        return t, body

    def array(self, fn):
        n = self.i32()
        return [fn() for _ in range(n)] if n > 0 else []

    def diag(self):
        mask = self.u8()
        if mask & 0x01:
            self.i32()
        if mask & 0x02:
            self.i32()
        if mask & 0x04:
            self.i32()
        if mask & 0x08:
            self.i32()
        if mask & 0x10:
            self.string()
        if mask & 0x20:
            self.u32()
        if mask & 0x40:
            self.diag()

    def variant(self):
        enc = self.u8()
        t = enc & 0x3F
        if t == 0:
            return None, None
        if enc & 0x80:
            n = self.i32()
            vals = [self._scalar(t) for _ in range(max(n, 0))]
            if enc & 0x40:
                self.array(self.i32)
            return t, vals
        return t, self._scalar(t)

    def _scalar(self, t):
        if t == 1:
            return self.boolean()
        if t == 2:
            return self._take("<b", 1)
        if t == 3:
            return self.u8()
        if t == 4:
            return self._take("<h", 2)
        if t == 5:
            return self.u16()
        if t == 6:
            return self.i32()
        if t == 7:
            return self.u32()
        if t == 8:
            return self.i64()
        if t == 9:
            return self._take("<Q", 8)
        if t == 10:
            return self.f32()
        if t == 11:
            return self.f64()
        if t in (12,):
            return self.string()
        if t == 13:
            return self.i64()
        if t in (15, 16):
            return self.bytestring()
        if t == 17 or t == 18:
            return self.nodeid()
        if t == 19:
            return self.u32()
        if t == 20:
            return self.qname()
        if t == 21:
            return self.ltext()
        if t == 22:
            return self.ext()
        raise ValueError("variant type %d" % t)

    def datavalue(self):
        mask = self.u8()
        vt = val = None
        status = GOOD
        if mask & 0x01:
            vt, val = self.variant()
        if mask & 0x02:
            status = self.u32()
        if mask & 0x04:
            self.i64()
        if mask & 0x10:
            self.u16()
        if mask & 0x08:
            self.i64()
        if mask & 0x20:
            self.u16()
        return vt, val, status

    def request_header(self):
        token = self.nodeid()
        self.i64()  # timestamp
        handle = self.u32()
        self.u32()  # return diagnostics
        self.string()  # audit entry
        self.u32()  # timeout hint
        self.ext()  # additional header
        return token, handle

    def app_description(self):
        self.string()
        self.string()
        self.ltext()
        self.u32()
        self.string()
        self.string()
        self.array(self.string)

    def signature(self):
        self.string()
        self.bytestring()


# ===========================================================================
# Address space
# ===========================================================================
class Node:
    __slots__ = ("nid", "cls", "name", "display", "desc", "refs", "typedef", "vtype", "get", "set", "rank")

    def __init__(self, nid, cls, name, display=None, desc="", typedef=None, vtype=None, get=None, set=None, rank=-1):
        self.nid = nid
        self.cls = cls
        self.name = name  # (ns, str)
        self.display = display or name[1]
        self.desc = desc
        self.refs = []  # (reftype, target nid, forward)
        self.typedef = typedef
        self.vtype = vtype
        self.get = get
        self.set = set
        self.rank = rank


class AddressSpace:
    def __init__(self):
        self.nodes = {}

    def add(self, node, parent=None, ref=HAS_COMPONENT):
        self.nodes[node.nid] = node
        if node.typedef:
            node.refs.append((HAS_TYPEDEF, node.typedef, True))
        if parent is not None:
            self.nodes[parent].refs.append((ref, node.nid, True))
            node.refs.append((ref, parent, False))
        return node

    def get(self, nid):
        return self.nodes.get(nid)


def build_space(app):
    io = app.io
    cfg = app.cfg
    sp = AddressSpace()
    start = now_dt()

    def obj(nid, name, parent, ref=ORGANIZES, typedef=FOLDER_TYPE, ns=0, desc=""):
        return sp.add(Node(nid, OBJECT, (ns, name), typedef=typedef, desc=desc), parent, ref)

    def var(nid, name, parent, vtype, get, set=None, ref=HAS_COMPONENT, ns=1, display=None, desc="", rank=-1, typedef=BASE_VAR_TYPE):
        return sp.add(
            Node(nid, VARIABLE, (ns, name), display, desc, typedef, vtype, get, set, rank),
            parent,
            ref,
        )

    obj((0, 84), "Root", None)
    obj((0, 85), "Objects", (0, 84))
    obj((0, 86), "Types", (0, 84))
    obj((0, 87), "Views", (0, 84))

    # Standard Server object: clients read these to check the connection.
    obj((0, 2253), "Server", (0, 85), typedef=(0, 2004))
    var((0, 2254), "ServerArray", (0, 2253), V_STRING, lambda: [app.opcua.app_uri()], ref=HAS_PROPERTY, ns=0, rank=1, typedef=PROPERTY_TYPE)
    var((0, 2255), "NamespaceArray", (0, 2253), V_STRING, lambda: ["http://opcfoundation.org/UA/", NS_URI], ref=HAS_PROPERTY, ns=0, rank=1, typedef=PROPERTY_TYPE)
    var((0, 2267), "ServiceLevel", (0, 2253), V_BYTE, lambda: 255, ref=HAS_PROPERTY, ns=0, typedef=PROPERTY_TYPE)

    def server_status():
        e = Enc()
        e.i64(start)
        e.i64(now_dt())
        e.i32(0)  # Running
        e.string("urn:campoalegro:campo-controller")  # BuildInfo.ProductUri
        e.string("Arduino")
        e.string("Campo Controller OPC UA")
        from .version import VERSION, label

        e.string(VERSION)  # SoftwareVersion
        e.string(label())  # BuildNumber: version + git commit
        e.i64(start)
        e.u32(0)
        e.ltext(None)
        return (864, bytes(e.b))

    var((0, 2256), "ServerStatus", (0, 2253), V_EXTOBJ, server_status, ns=0, typedef=(0, 2138))
    var((0, 2257), "StartTime", (0, 2256), V_DATETIME, lambda: start, ns=0)
    var((0, 2258), "CurrentTime", (0, 2256), V_DATETIME, now_dt, ns=0)
    var((0, 2259), "State", (0, 2256), V_INT32, lambda: 0, ns=0)
    sp.nodes[(0, 2256)].vtype = V_EXTOBJ

    # the device
    obj((1, "CampoController"), "CampoController", (0, 85), typedef=BASE_OBJECT_TYPE, ns=1, desc="Campo Controller on an %s" % BOARD.MODEL)
    obj((1, "Outputs"), "Outputs", (1, "CampoController"), ref=HAS_COMPONENT, ns=1)
    obj((1, "Inputs"), "Inputs", (1, "CampoController"), ref=HAS_COMPONENT, ns=1)

    word = output_word(BOARD)
    word = word[0].upper() + word[1:]  # Relay1.. on the Opta, Output1.. on the GIGA
    for i in range(NUM_RELAYS):

        def g(i=i):
            return io.get_relay(i)

        def s(v, i=i):
            io.set_relay(i, v)

        label = BOARD.OUTPUTS[i][1]
        var((1, "%s%d" % (word, i + 1)), "%s%d" % (word, i + 1), (1, "Outputs"), V_BOOL, g, s,
            display=cfg["relay_names"][i],
            desc=("Relay output %s" if BOARD.OUTPUT_KIND == "relay" else "Digital output pin %s") % label)

    for i in range(NUM_INPUTS):
        label = BOARD.INPUTS[i][1]
        var((1, "Input%d" % (i + 1)), "Input%d" % (i + 1), (1, "Inputs"), V_BOOL,
            lambda i=i: io.input_state(i), display=cfg["input_names"][i],
            desc="Digital state of input %s" % label)
        var((1, "Input%d_Voltage" % (i + 1)), "Input%d_Voltage" % (i + 1), (1, "Inputs"), V_FLOAT,
            lambda i=i: io.voltage(i), display=cfg["input_names"][i] + " (V)",
            desc="Voltage on input %s (%s)" % (label, BOARD.INPUT_KIND))

    var((1, "UserButton"), "UserButton", (1, "CampoController"), V_BOOL, io.button, desc="%s button pressed" % BOARD.BUTTON_NAME)
    var((1, "Model"), "Model", (1, "CampoController"), V_STRING, lambda: BOARD.MODEL, desc="Board this runs on")
    var((1, "Uptime"), "Uptime", (1, "CampoController"), V_UINT32, app.uptime, desc="Seconds since boot")
    return sp


# ===========================================================================
# Sessions / subscriptions
# ===========================================================================
class MonitoredItem:
    def __init__(self, mid, handle, node, attr):
        self.id = mid
        self.handle = handle
        self.node = node
        self.attr = attr
        self.last = None  # last value sent
        self.sent = False


class Subscription:
    def __init__(self, sid, interval, keepalive, lifetime):
        self.id = sid
        self.interval = interval
        self.keepalive = keepalive
        self.lifetime = lifetime
        self.items = {}
        self.seq = 1
        self.enabled = True
        self.last_pub = ticks_ms()
        self.idle = 0  # intervals without a publish


class Session:
    def __init__(self, sid, token):
        self.id = sid
        self.token = token
        self.active = False
        self.subs = {}
        self.publish_q = []  # (request_id, handle)


def _clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


# ===========================================================================
# Server
# ===========================================================================
class OPCUAServer:
    def __init__(self, app):
        self.app = app
        self.port = 4840
        self.space = build_space(app)
        self.sessions = {}  # token -> Session
        self._ids = 1000
        self.connections = 0

    def _next(self):
        self._ids += 1
        return self._ids

    def app_uri(self):
        return "urn:campoalegro:campo-controller:%s" % self.app.uid

    def url(self):
        return "opc.tcp://%s:%d" % (self.app.wifi.ip(), self.port)

    def session_count(self):
        return len(self.sessions)

    async def start(self, port):
        self.port = port
        srv = await asyncio.start_server(self._conn, "0.0.0.0", port, backlog=4)
        print("opcua: listening on", self.url())
        return srv

    # ---- descriptions --------------------------------------------------
    def _enc_app_desc(self, e, url=None):
        e.string(self.app_uri())
        e.string("urn:campoalegro:campo-controller")
        e.ltext("%s (%s)" % (BOARD.MODEL, self.app.cfg["hostname"]))
        e.u32(0)  # Server
        e.string(None)
        e.string(None)
        e.array([url or self.url()], e.string)

    def _enc_endpoint(self, e, url):
        e.string(url)
        self._enc_app_desc(e, url)
        e.bytestring(None)  # certificate
        e.u32(1)  # MessageSecurityMode None
        e.string(POLICY_NONE)
        cfg = self.app.cfg
        if cfg["opcua_user"]:
            policies = [("username", 1)]
        else:
            policies = [("anonymous", 0)]

        def pol(p):
            e.string(p[0])
            e.u32(p[1])
            e.string(None)
            e.string(None)
            e.string(POLICY_NONE if p[1] == 1 else None)

        e.array(policies, pol)
        e.string(TRANSPORT)
        e.u8(0)

    # ---- connection ----------------------------------------------------
    async def _conn(self, r, w):
        self.connections += 1
        ch = Channel(self, r, w)
        try:
            await ch.run()
        except Exception as e:
            if not isinstance(e, (EOFError, OSError)) and "IncompleteRead" not in type(e).__name__:
                print("opcua: connection error:", repr(e))
        finally:
            ch.closed = True
            for tok in ch.sessions:
                self.sessions.pop(tok, None)
            self.connections -= 1
            try:
                w.close()
                await w.wait_closed()
            except Exception:
                pass


class Channel:
    def __init__(self, server, r, w):
        self.srv = server
        self.r = r
        self.w = w
        self.id = server._next()
        self.token_id = 1
        self.seq = 1
        self.lock = asyncio.Lock()
        self.client_buf = 65536
        self.sessions = []
        self.closed = False
        self.pub_task = None
        self.endpoint_url = None

    async def _read(self, n):
        return await self.r.readexactly(n)

    async def _send(self, kind, body):
        async with self.lock:
            msg = bytearray(kind + b"F")
            msg += struct.pack("<I", 8 + len(body))
            msg += body
            self.w.write(msg)
            await self.w.drain()

    async def send_msg(self, req_id, type_id, body, kind=b"MSG"):
        e = Enc()
        e.u32(self.id)
        e.u32(self.token_id)
        e.u32(self.seq)
        e.u32(req_id)
        self.seq += 1
        e.nodeid((0, type_id))
        e.raw(body)
        await self._send(kind, e.b)

    async def fault(self, req_id, handle, status):
        e = Enc()
        e.response_header(handle, status)
        await self.send_msg(req_id, 397, e.b)

    async def error(self, code, reason):
        e = Enc()
        e.u32(code)
        e.string(reason)
        await self._send(b"ERR", e.b)

    async def run(self):
        partial = bytearray()
        while not self.closed:
            hdr = await self._read(8)
            kind = bytes(hdr[:3])
            chunk = hdr[3:4]
            size = struct.unpack("<I", hdr[4:8])[0]
            if size < 8 or size > MAX_MSG:
                await self.error(0x80080000, "bad message size")
                return
            body = await self._read(size - 8)
            if kind == b"HEL":
                await self._hello(body)
            elif kind == b"OPN":
                await self._open(body)
            elif kind == b"CLO":
                return
            elif kind == b"MSG":
                # symmetric header (channel id, token id) + sequence header
                seq_req = body[8:16]
                if chunk == b"C":
                    if not partial:
                        partial += body[:16]
                    partial += body[16:]
                    continue
                if chunk == b"A":
                    partial = bytearray()
                    continue
                if partial:
                    partial += body[16:]
                    body = partial
                    partial = bytearray()
                req_id = struct.unpack("<I", seq_req[4:8])[0]
                await self._dispatch(req_id, Dec(body, 16))
            else:
                await self.error(0x80080000, "unexpected message")
                return

    async def _hello(self, body):
        d = Dec(body)
        d.u32()  # protocol version
        recv = d.u32()  # client's receive buffer = our max send chunk
        d.u32()
        d.u32()
        d.u32()
        self.endpoint_url = d.string()
        self.client_buf = recv
        e = Enc()
        e.u32(0)
        e.u32(RECV_BUF)
        e.u32(RECV_BUF)
        e.u32(MAX_MSG)
        e.u32(0)
        await self._send(b"ACK", e.b)

    async def _open(self, body):
        d = Dec(body)
        d.u32()  # channel id
        policy = d.string()
        d.bytestring()
        d.bytestring()
        d.u32()  # seq
        req_id = d.u32()
        d.nodeid()  # OpenSecureChannelRequest
        _, handle = d.request_header()
        d.u32()  # client protocol version
        req_type = d.u32()
        mode = d.u32()
        d.bytestring()
        lifetime = d.u32()
        if policy != POLICY_NONE or mode != 1:
            await self.error(BAD_SECURITY_POLICY_REJECTED, "only SecurityPolicy None is supported")
            self.closed = True
            return
        if req_type == 1:
            self.token_id += 1
        e = Enc()
        e.u32(self.id)
        e.string(POLICY_NONE)
        e.bytestring(None)
        e.bytestring(None)
        e.u32(self.seq)
        e.u32(req_id)
        self.seq += 1
        e.nodeid((0, 449))
        e.response_header(handle)
        e.u32(0)
        e.u32(self.id)
        e.u32(self.token_id)
        e.i64(now_dt())
        e.u32(_clamp(lifetime or 3600000, 60000, 3600000))
        e.bytestring(b"")
        await self._send(b"OPN", e.b)

    # ---- dispatch ------------------------------------------------------
    async def _dispatch(self, req_id, d):
        type_id = d.nodeid()[1]
        token, handle = d.request_header()
        h = HANDLERS.get(type_id)
        if h is None:
            await self.fault(req_id, handle, BAD_SERVICE_UNSUPPORTED)
            return
        fn, needs_session = h
        sess = None
        if needs_session:
            sess = self.srv.sessions.get(token)
            if sess is None:
                await self.fault(req_id, handle, BAD_SESSION_ID_INVALID)
                return
            if needs_session == 2 and not sess.active:
                await self.fault(req_id, handle, BAD_SESSION_NOT_ACTIVATED)
                return
        try:
            res = await fn(self, d, sess, req_id, handle)
        except Exception as e:
            print("opcua: service %d failed: %r" % (type_id, e))
            await self.fault(req_id, handle, BAD_DECODING)
            return
        if res is not None:
            await self.send_msg(req_id, res[0], res[1])

    # ---- discovery -----------------------------------------------------
    def url(self):
        u = self.endpoint_url or ''
        return u if u.startswith('opc.tcp://') else self.srv.url()

    async def find_servers(self, d, s, rid, h):
        e = Enc()
        e.response_header(h)
        e.i32(1)
        self.srv._enc_app_desc(e, self.url())
        return 425, e.b

    async def get_endpoints(self, d, s, rid, h):
        e = Enc()
        e.response_header(h)
        e.i32(1)
        self.srv._enc_endpoint(e, self.url())
        return 431, e.b

    # ---- session -------------------------------------------------------
    async def create_session(self, d, s, rid, h):
        d.app_description()
        d.string()  # server uri
        d.string()  # endpoint url
        d.string()  # session name
        d.bytestring()  # client nonce
        d.bytestring()  # client cert
        timeout = d.f64()
        if len(self.srv.sessions) >= 4:
            return 397, self._fault_body(h, BAD_TOO_MANY_SESSIONS)
        sid = (1, self.srv._next())
        token = (1, self.srv._next() * 7919 + (ticks_ms() & 0xFFFF))
        sess = Session(sid, token)
        self.srv.sessions[token] = sess
        self.sessions.append(token)
        e = Enc()
        e.response_header(h)
        e.nodeid(sid)
        e.nodeid(token)
        e.f64(_clamp(timeout or 60000, 10000, 3600000))
        e.bytestring(bytes(32))  # server nonce
        e.bytestring(None)  # certificate
        e.i32(1)
        self.srv._enc_endpoint(e, self.url())
        e.i32(0)  # software certificates
        e.string(None)  # signature algorithm
        e.bytestring(None)
        e.u32(MAX_MSG)
        return 464, e.b

    def _fault_body(self, h, status):
        e = Enc()
        e.response_header(h, status)
        return e.b

    async def activate_session(self, d, s, rid, h):
        d.signature()
        d.array(lambda: (d.bytestring(), d.bytestring()))
        d.array(d.string)
        tok_type, body = d.ext()
        cfg = self.srv.app.cfg
        tid = tok_type[1]
        if cfg["opcua_user"]:
            ok = False
            if tid == 324 and body:  # UserNameIdentityToken
                b = Dec(body)
                b.string()  # policy id
                user = b.string()
                pw = b.bytestring() or b""
                alg = b.string()
                ok = not alg and user == cfg["opcua_user"] and pw.decode("utf-8", "ignore") == cfg["opcua_password"]
            if not ok:
                return 397, self._fault_body(h, BAD_USER_ACCESS_DENIED if tid == 324 else BAD_IDENTITY_TOKEN_REJECTED)
        elif tid not in (321, 0):  # AnonymousIdentityToken (or none)
            return 397, self._fault_body(h, BAD_IDENTITY_TOKEN_REJECTED)
        s.active = True
        if s.token not in self.sessions:  # session moved to this channel
            self.sessions.append(s.token)
        e = Enc()
        e.response_header(h)
        e.bytestring(bytes(32))
        e.i32(0)
        e.i32(0)
        return 470, e.b

    async def close_session(self, d, s, rid, h):
        self.srv.sessions.pop(s.token, None)
        if s.token in self.sessions:
            self.sessions.remove(s.token)
        e = Enc()
        e.response_header(h)
        return 476, e.b

    # ---- browse --------------------------------------------------------
    def _refs(self, node, direction, ref_type, subtypes, cls_mask):
        allowed = None
        if ref_type != (0, 0) and ref_type[0] == 0:
            rt = ref_type[1]
            if subtypes and rt in SUBTYPES:
                allowed = SUBTYPES[rt]
            else:
                allowed = (rt,)
        out = []
        for rt, target, fwd in node.refs:
            if direction == 0 and not fwd or direction == 1 and fwd:
                continue
            if allowed is not None and rt not in allowed:
                continue
            t = self.srv.space.get(target)
            if cls_mask and t is not None and not (t.cls & cls_mask):
                continue
            if cls_mask and t is None and not (cls_mask & 8):  # type nodes = ObjectType/VariableType
                continue
            out.append((rt, target, fwd, t))
        return out

    def _enc_ref(self, e, ref):
        rt, target, fwd, t = ref
        e.nodeid((0, rt))
        e.boolean(fwd)
        e.nodeid(target)
        if t is not None:
            e.qname(t.name[0], t.name[1])
            e.ltext(t.display)
            e.u32(t.cls)
            e.nodeid(t.typedef or (0, 0))
        else:  # a standard type node we don't model
            names = {61: "FolderType", 58: "BaseObjectType", 63: "BaseDataVariableType", 68: "PropertyType", 2004: "ServerType", 2138: "ServerStatusType"}
            nm = names.get(target[1], str(target[1]))
            e.qname(0, nm)
            e.ltext(nm)
            e.u32(16 if target[1] in (63, 68, 2138) else 8)
            e.nodeid((0, 0))

    async def browse(self, d, s, rid, h):
        d.nodeid()
        d.i64()
        d.u32()  # view
        d.u32()  # max refs
        n = d.i32()
        e = Enc()
        e.response_header(h)
        e.i32(max(n, 0))
        for _ in range(max(n, 0)):
            nid = d.nodeid()
            direction = d.u32()
            ref_type = d.nodeid()
            subtypes = d.boolean()
            cls_mask = d.u32()
            d.u32()  # result mask
            node = self.srv.space.get(nid)
            if node is None:
                e.u32(BAD_NODE_ID_UNKNOWN)
                e.bytestring(None)
                e.i32(0)
                continue
            refs = self._refs(node, direction, ref_type, subtypes, cls_mask)
            e.u32(GOOD)
            e.bytestring(None)
            e.i32(len(refs))
            for ref in refs:
                self._enc_ref(e, ref)
        e.i32(0)
        return 530, e.b

    async def browse_next(self, d, s, rid, h):
        d.boolean()
        cps = d.array(d.bytestring)
        e = Enc()
        e.response_header(h)
        e.i32(len(cps))
        for _ in cps:
            e.u32(0x804A0000)  # BadContinuationPointInvalid
            e.bytestring(None)
            e.i32(0)
        e.i32(0)
        return 536, e.b

    async def translate(self, d, s, rid, h):
        n = d.i32()
        e = Enc()
        e.response_header(h)
        e.i32(max(n, 0))
        for _ in range(max(n, 0)):
            cur = d.nodeid()
            elems = d.array(lambda: (d.nodeid(), d.boolean(), d.boolean(), d.qname()))
            ok = self.srv.space.get(cur) is not None
            for ref_type, inverse, subtypes, target in elems:
                if not ok:
                    break
                node = self.srv.space.get(cur)
                found = None
                for rt, tgt, fwd, t in self._refs(node, 1 if inverse else 0, ref_type, subtypes, 0):
                    if t is not None and t.name == target:
                        found = tgt
                        break
                if found is None:
                    ok = False
                else:
                    cur = found
            if ok and elems:
                e.u32(GOOD)
                e.i32(1)
                e.nodeid(cur)
                e.u32(0xFFFFFFFF)
            else:
                e.u32(BAD_NO_MATCH)
                e.i32(0)
        e.i32(0)
        return 557, e.b

    # ---- read / write --------------------------------------------------
    def _read_attr(self, e, nid, attr, ts=True):
        node = self.srv.space.get(nid)
        if node is None:
            e.datavalue(status=BAD_NODE_ID_UNKNOWN)
            return
        is_var = node.cls == VARIABLE
        if attr == 1:
            e.datavalue(V_NODEID, node.nid)
        elif attr == 2:
            e.datavalue(V_INT32, node.cls)
        elif attr == 3:
            e.datavalue(V_QNAME, node.name)
        elif attr == 4:
            e.datavalue(V_LTEXT, node.display)
        elif attr == 5:
            e.datavalue(V_LTEXT, node.desc or "")
        elif attr in (6, 7):
            e.datavalue(V_UINT32, 0)
        elif attr == 12 and not is_var:
            e.datavalue(V_BYTE, 1 if node.nid == (0, 2253) else 0)
        elif not is_var:
            e.datavalue(status=BAD_ATTRIBUTE_ID_INVALID)
        elif attr == 13:
            try:
                e.datavalue(node.vtype, node.get(), ts=now_dt() if ts else None)
            except Exception as ex:
                print("opcua: read %r failed: %r" % (nid, ex))
                e.datavalue(status=0x80020000)  # BadInternalError
        elif attr == 14:
            dt = 862 if node.vtype == V_EXTOBJ else DATATYPE_OF.get(node.vtype, 24)
            e.datavalue(V_NODEID, (0, dt))
        elif attr == 15:
            e.datavalue(V_INT32, node.rank)
        elif attr == 16:
            e.datavalue(V_UINT32, [0] if node.rank == 1 else [])
        elif attr in (17, 18):
            e.datavalue(V_BYTE, 3 if node.set else 1)
        elif attr == 19:
            e.datavalue(V_DOUBLE, 100.0)
        elif attr == 20:
            e.datavalue(V_BOOL, False)
        else:
            e.datavalue(status=BAD_ATTRIBUTE_ID_INVALID)

    async def read(self, d, s, rid, h):
        d.f64()  # max age
        tsr = d.u32()
        items = d.array(lambda: (d.nodeid(), d.u32(), d.string(), d.qname()))
        e = Enc()
        e.response_header(h, GOOD if items else BAD_NOTHING_TO_DO)
        e.i32(len(items))
        for nid, attr, _, _ in items:
            self._read_attr(e, nid, attr, tsr != 3)
        e.i32(0)
        return 634, e.b

    async def write(self, d, s, rid, h):
        n = d.i32()
        results = []
        for _ in range(max(n, 0)):
            nid = d.nodeid()
            attr = d.u32()
            d.string()
            vt, val, _ = d.datavalue()
            node = self.srv.space.get(nid)
            if node is None:
                results.append(BAD_NODE_ID_UNKNOWN)
            elif attr != 13 or node.set is None:
                results.append(BAD_NOT_WRITABLE)
            elif node.vtype == V_BOOL and (vt == V_BOOL or vt in (2, 3, 4, 5, 6, 7, 8, 9)):
                node.set(bool(val))
                results.append(GOOD)
            else:
                results.append(BAD_TYPE_MISMATCH)
        e = Enc()
        e.response_header(h)
        e.statuses(results)
        e.i32(0)
        return 676, e.b

    # ---- subscriptions -------------------------------------------------
    async def create_subscription(self, d, s, rid, h):
        interval = d.f64()
        lifetime = d.u32()
        keepalive = d.u32()
        d.u32()
        enabled = d.boolean()
        interval = _clamp(interval or 500, 100, 60000)
        keepalive = _clamp(keepalive or 10, 1, 1000)
        lifetime = max(lifetime, keepalive * 3)
        sub = Subscription(self.srv._next(), interval, keepalive, lifetime)
        sub.enabled = enabled
        s.subs[sub.id] = sub
        if self.pub_task is None:
            self.pub_task = asyncio.create_task(self._publisher())
        e = Enc()
        e.response_header(h)
        e.u32(sub.id)
        e.f64(interval)
        e.u32(lifetime)
        e.u32(keepalive)
        return 790, e.b

    async def modify_subscription(self, d, s, rid, h):
        sub = s.subs.get(d.u32())
        if sub is None:
            return 397, self._fault_body(h, BAD_SUBSCRIPTION_ID_INVALID)
        sub.interval = _clamp(d.f64() or 500, 100, 60000)
        sub.lifetime = d.u32()
        sub.keepalive = _clamp(d.u32() or 10, 1, 1000)
        sub.lifetime = max(sub.lifetime, sub.keepalive * 3)
        e = Enc()
        e.response_header(h)
        e.f64(sub.interval)
        e.u32(sub.lifetime)
        e.u32(sub.keepalive)
        return 796, e.b

    async def set_publishing_mode(self, d, s, rid, h):
        enabled = d.boolean()
        ids = d.array(d.u32)
        res = []
        for i in ids:
            sub = s.subs.get(i)
            if sub:
                sub.enabled = enabled
            res.append(GOOD if sub else BAD_SUBSCRIPTION_ID_INVALID)
        e = Enc()
        e.response_header(h)
        e.statuses(res)
        e.i32(0)
        return 802, e.b

    async def delete_subscriptions(self, d, s, rid, h):
        ids = d.array(d.u32)
        res = [GOOD if s.subs.pop(i, None) else BAD_SUBSCRIPTION_ID_INVALID for i in ids]
        e = Enc()
        e.response_header(h)
        e.statuses(res)
        e.i32(0)
        if not s.subs:  # answer parked publish requests
            for prid, ph, _ in s.publish_q:
                await self.fault(prid, ph, BAD_NO_SUBSCRIPTION)
            s.publish_q = []
        return 850, e.b

    async def create_monitored_items(self, d, s, rid, h):
        sub = s.subs.get(d.u32())
        d.u32()  # timestamps to return
        n = d.i32()
        e = Enc()
        if sub is None:
            return 397, self._fault_body(h, BAD_SUBSCRIPTION_ID_INVALID)
        e.response_header(h)
        e.i32(max(n, 0))
        for _ in range(max(n, 0)):
            nid = d.nodeid()
            attr = d.u32()
            d.string()
            d.qname()
            d.u32()  # monitoring mode
            handle = d.u32()
            sampling = d.f64()
            d.ext()  # filter
            d.u32()  # queue size
            d.boolean()
            node = self.srv.space.get(nid)
            if node is None:
                e.u32(BAD_NODE_ID_UNKNOWN)
                e.u32(0)
            elif attr != 13 and not 1 <= attr <= 20:
                e.u32(BAD_ATTRIBUTE_ID_INVALID)
                e.u32(0)
            else:
                mid = self.srv._next()
                sub.items[mid] = MonitoredItem(mid, handle, node, attr)
                e.u32(GOOD)
                e.u32(mid)
            e.f64(max(sampling, 100.0) if sampling > 0 else sub.interval)
            e.u32(1)
            e.ext_none()
        e.i32(0)
        return 754, e.b

    async def delete_monitored_items(self, d, s, rid, h):
        sub = s.subs.get(d.u32())
        ids = d.array(d.u32)
        if sub is None:
            return 397, self._fault_body(h, BAD_SUBSCRIPTION_ID_INVALID)
        res = [GOOD if sub.items.pop(i, None) else BAD_MONITORED_ITEM_ID_INVALID for i in ids]
        e = Enc()
        e.response_header(h)
        e.statuses(res)
        e.i32(0)
        return 784, e.b

    async def publish(self, d, s, rid, h):
        acks = d.array(lambda: (d.u32(), d.u32()))
        if not s.subs:
            return 397, self._fault_body(h, BAD_NO_SUBSCRIPTION)
        s.publish_q.append((rid, h, len(acks)))
        if len(s.publish_q) > 10:
            orid, oh, _ = s.publish_q.pop(0)
            await self.fault(orid, oh, BAD_TOO_MANY_PUBLISH)
        return None  # answered later by the publisher

    async def republish(self, d, s, rid, h):
        return 397, self._fault_body(h, BAD_MESSAGE_NOT_AVAILABLE)

    def _sample(self, item):
        e = Enc()
        self._read_attr(e, item.node.nid, item.attr, ts=False)
        return bytes(e.b)

    async def _publisher(self):
        while not self.closed:
            await asyncio.sleep(0.05)
            now = ticks_ms()
            for tok in list(self.sessions):
                s = self.srv.sessions.get(tok)
                if s is None:
                    continue
                for sub in list(s.subs.values()):
                    if ticks_diff(now, sub.last_pub) < sub.interval:
                        continue
                    sub.last_pub = now
                    changes = []
                    if sub.enabled:
                        for it in sub.items.values():
                            v = self._sample(it)
                            if not it.sent or v != it.last:
                                changes.append((it, v))
                    if not s.publish_q:
                        sub.idle += 1
                        if sub.idle > sub.lifetime:
                            s.subs.pop(sub.id, None)
                        continue
                    if changes or sub.idle + 1 >= sub.keepalive:
                        rid, h, nacks = s.publish_q.pop(0)
                        await self._send_publish(sub, rid, h, nacks, changes)
                        sub.idle = 0
                    else:
                        sub.idle += 1

    async def _send_publish(self, sub, rid, h, nacks, changes):
        ts = now_dt()
        e = Enc()
        e.response_header(h)
        e.u32(sub.id)
        e.i32(0)  # available sequence numbers (no republish support)
        e.boolean(False)
        if changes:
            e.u32(sub.seq)
            sub.seq += 1
            e.i64(ts)
            body = Enc()
            body.i32(len(changes))
            for it, raw in changes:
                body.u32(it.handle)
                # sampled DataValue without timestamps -> add the timestamps now
                if raw[0] & 0x01 and not raw[0] & 0x0C:
                    body.u8(raw[0] | 0x0C)
                    body.raw(raw[1:])
                    body.i64(ts)
                    body.i64(ts)
                else:
                    body.raw(raw)
                it.last = raw
                it.sent = True
            body.i32(0)
            e.i32(1)
            e.ext(811, bytes(body.b))  # DataChangeNotification
        else:  # keep-alive
            e.u32(sub.seq)
            e.i64(ts)
            e.i32(0)
        e.statuses([GOOD] * nacks)
        e.i32(0)
        await self.send_msg(rid, 829, e.b)


# type id of request -> (handler, needs session: 0 no, 1 exists, 2 activated)
HANDLERS = {
    422: (Channel.find_servers, 0),
    428: (Channel.get_endpoints, 0),
    461: (Channel.create_session, 0),
    467: (Channel.activate_session, 1),
    473: (Channel.close_session, 1),
    527: (Channel.browse, 2),
    533: (Channel.browse_next, 2),
    554: (Channel.translate, 2),
    631: (Channel.read, 2),
    673: (Channel.write, 2),
    787: (Channel.create_subscription, 2),
    793: (Channel.modify_subscription, 2),
    799: (Channel.set_publishing_mode, 2),
    847: (Channel.delete_subscriptions, 2),
    751: (Channel.create_monitored_items, 2),
    781: (Channel.delete_monitored_items, 2),
    826: (Channel.publish, 2),
    832: (Channel.republish, 2),
}
