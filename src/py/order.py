import sys
import json
import time
from py_clob_client.client import ClobClient
from py_clob_client.order_builder.constants import BUY, SELL
from py_clob_client.clob_types import (
    BalanceAllowanceParams,
    OrderArgs,
    MarketOrderArgs,
    OrderType,
    PartialCreateOrderOptions,
)
from eth_account import Account


HOST = "https://clob.polymarket.com"
CHAIN_ID = 137

ORDER_TYPES = {
    "GTC": OrderType.GTC,
    "GTD": OrderType.GTD,
    "FOK": OrderType.FOK,
    "FAK": OrderType.FAK,
}


def build_client(private_key: str) -> ClobClient:
    client = ClobClient(HOST, key=private_key, chain_id=CHAIN_ID)
    api_creds = client.create_or_derive_api_creds()

    if api_creds is None:
        raise RuntimeError(
            "create_or_derive_api_creds() returned None. "
            "Check network and that the wallet is registered on Polymarket."
        )

    return ClobClient(
        HOST,
        key=private_key,
        chain_id=CHAIN_ID,
        creds=api_creds,
        signature_type=2,
        funder="0x1248BC7B385497342b620CE4D8547229862C312B"
    )


def resolve_options(tick_size: str, neg_risk: str) -> PartialCreateOrderOptions:
    return PartialCreateOrderOptions(
        tick_size=tick_size if tick_size != "auto" else None,
        neg_risk=neg_risk.lower() == "true" if neg_risk != "auto" else None,
    )


def place_limit_order(client, token_id, side, amount, price, options, order_type, expiration_seconds):
    """GTC / GTD — two-step: sign locally, then post with the desired order type."""
    expiration = 0
    if order_type == OrderType.GTD:
        expiration = int(time.time()) + 60 + int(expiration_seconds)

    signed = client.create_order(
        OrderArgs(
            token_id=token_id,
            side=side,
            size=amount,
            price=price,
            expiration=expiration,
        ),
        options=options,
    )

    # print(json.dumps({
    #         "success": False,
    #         "errorMsg": "-------------------",
    #     }))


    return client.post_order(signed, orderType=order_type)


def place_market_order(client, token_id, side, amount, price, options, order_type):
    """FOK / FAK — sign a market order, then post with the desired order type.
    price acts as worst-price limit (slippage protection).
    BUY amount = dollars to spend, SELL amount = shares to sell.
    """
    
    signed = client.create_market_order(
        MarketOrderArgs(
            token_id=token_id,
            side=side,
            size=amount,
            price=price,
        ),
        options=options,
    )

    # print(json.dumps({
    #         "success": False,
    #         "errorMsg": "=====================",
    #     }))

    return client.post_order(signed, orderType=order_type)


def main():
    if len(sys.argv) < 6:
        print(json.dumps({
            "success": False,
            "errorMsg": "Usage: order.py <private_key> <token_id> <side> <amount> <price> "
                        "[order_type=GTC] [tick_size=0.01] [neg_risk=false] [expiration_seconds=3600]",
        }))
        sys.exit(1)

    private_key = sys.argv[1]
    token_id = sys.argv[2]
    side_str = sys.argv[3].upper()
    amount = float(sys.argv[4])
    price = float(sys.argv[5])
    order_type_str = sys.argv[6].upper() if len(sys.argv) > 6 else "GTC"
    tick_size = sys.argv[7] if len(sys.argv) > 7 else "0.01"
    neg_risk = sys.argv[8] if len(sys.argv) > 8 else "false"
    expiration_seconds = sys.argv[9] if len(sys.argv) > 9 else "3600"

    side = BUY if side_str == "BUY" else SELL

    if order_type_str not in ORDER_TYPES:
        print(json.dumps({
            "success": False,
            "errorMsg": f"Unknown order type '{order_type_str}'. Must be one of: GTC, GTD, FOK, FAK",
        }))
        sys.exit(1)
    order_type = ORDER_TYPES[order_type_str]

    try:
        client = build_client(private_key)

        # Pass BalanceAllowanceParams() to avoid py-clob-client bug #83 (crashes when params is None)
        # print(json.dumps({"success": True, "balance": client.get_balance_allowance(BalanceAllowanceParams())}))

        # print(json.dumps({"success": True, "address": client.get_balance_allowance()}))
        options = resolve_options(tick_size, neg_risk)

        is_market_order = order_type in (OrderType.FOK, OrderType.FAK)

        if is_market_order:
            response = place_market_order(client, token_id, side, amount, price, options, order_type)
        else:
            response = place_limit_order(client, token_id, side, amount, price, options, order_type, expiration_seconds)

        print(json.dumps(response))

    except Exception as e:
        print(json.dumps({"success": False, "errorMsg": str(e)}))
        sys.exit(1)


if __name__ == "__main__":
    main()
