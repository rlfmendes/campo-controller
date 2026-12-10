import asyncio

import pytest
from asyncua import Client, ua


def run(coro):
    return asyncio.run(coro)


def test_endpoints(device):
    async def go():
        c = Client(device.opcua_url)
        eps = await c.connect_and_get_server_endpoints()
        assert eps[0].SecurityPolicyUri.endswith("#None")
        assert eps[0].UserIdentityTokens[0].TokenType == ua.UserTokenType.Anonymous

    run(go())


def test_browse_tree(device):
    async def go():
        async with Client(device.opcua_url) as c:
            names = [(await n.read_browse_name()).Name for n in await c.nodes.objects.get_children()]
            assert names == ["Server", "CampoController"]
            opta = await c.nodes.objects.get_child(["1:CampoController"])
            kids = sorted([(await n.read_browse_name()).Name for n in await opta.get_children()])
            assert kids == ["Inputs", "Model", "Outputs", "Uptime", "UserButton"]
            outs = await opta.get_child(["1:Outputs"])
            assert len(await outs.get_children()) == 4
            ns = await c.get_namespace_array()
            assert ns[1] == "urn:campoalegro:campo-controller"
            assert await c.nodes.server_state.read_value() == 0

    run(go())


def test_read_inputs(device):
    device.post("/api/sim/inputs", {"voltages": [8.25, 1.0]})

    async def go():
        async with Client(device.opcua_url) as c:
            v = await c.get_node("ns=1;s=Input1_Voltage").read_value()
            assert v == pytest.approx(8.25, abs=0.01)
            assert await c.get_node("ns=1;s=Input1").read_value() is True
            assert await c.get_node("ns=1;s=Input2").read_value() is False
            dt = await c.get_node("ns=1;s=Input1_Voltage").read_data_type()
            assert dt == ua.NodeId(10)  # Float

    run(go())


def test_write_relay_visible_in_rest(device):
    async def go():
        async with Client(device.opcua_url) as c:
            relay = c.get_node("ns=1;s=Relay3")
            await relay.write_value(ua.DataValue(ua.Variant(True, ua.VariantType.Boolean)))
            assert await relay.read_value() is True
            with pytest.raises(ua.UaStatusCodeError):
                await c.get_node("ns=1;s=Input1").write_value(ua.DataValue(ua.Variant(True, ua.VariantType.Boolean)))
            with pytest.raises(ua.UaStatusCodeError):
                await c.get_node("ns=1;s=Nope").read_value()

    run(go())
    assert device.get("/api/outputs/3")[1]["state"] is True


def test_subscription_sees_rest_changes(device):
    async def go():
        async with Client(device.opcua_url) as c:
            seen = []

            class Handler:
                def datachange_notification(self, node, val, data):
                    seen.append(val)

            sub = await c.create_subscription(100, Handler())
            await sub.subscribe_data_change(c.get_node("ns=1;s=Relay1"))
            for _ in range(30):
                if seen:
                    break
                await asyncio.sleep(0.1)
            assert seen == [False]  # initial value
            await asyncio.get_running_loop().run_in_executor(None, device.put, "/api/outputs/1", {"state": True})
            for _ in range(30):
                if len(seen) > 1:
                    break
                await asyncio.sleep(0.1)
            assert seen[-1] is True
            await sub.delete()

    run(go())


def test_username_auth(device_factory):
    dev = device_factory(opcua_user="operator", opcua_password="pw123")

    async def go():
        c = Client(dev.opcua_url)
        c.set_user("operator")
        c.set_password("wrong")
        with pytest.raises(Exception):
            await c.connect()
        c = Client(dev.opcua_url)
        c.set_user("operator")
        c.set_password("pw123")
        async with c:
            assert await c.get_node("ns=1;s=Relay1").read_value() is False

    run(go())


def test_endpoint_url_follows_client(device):
    """Behind port forwarding the client's own address must come back."""
    url = device.opcua_url.replace("127.0.0.1", "localhost")

    async def go():
        eps = await Client(url).connect_and_get_server_endpoints()
        assert eps[0].EndpointUrl == url

    run(go())
