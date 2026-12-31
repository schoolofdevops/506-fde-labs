import client


def test_fetch_orders_returns_every_order(api_url):
    orders = client.fetch_orders(api_url)
    assert len(orders) == 23
    assert len({o["id"] for o in orders}) == 23
