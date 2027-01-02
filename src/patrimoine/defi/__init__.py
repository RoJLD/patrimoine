"""Reading DeFi positions from public addresses (wi-patrimoine-defi-read): read only, off until the owner turns it on.

``config`` holds the wallets (``defi.yaml``), ``rpc`` asks a public node, ``aave`` reads one protocol, ``reading`` puts the
answers together. Nothing here takes a private key, signs or sends a transaction: the one call made to a contract is
``eth_call``, which changes nothing. Asking shows the node the wallet's address and this computer's IP address.
"""
