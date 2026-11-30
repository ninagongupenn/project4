from web3 import Web3
from web3.providers.rpc import HTTPProvider
from web3.middleware import ExtraDataToPOAMiddleware #Necessary for POA chains
from pathlib import Path
import json
from datetime import datetime
import pandas as pd


def scan_blocks(chain, start_block, end_block, contract_address, eventfile='deposit_logs.csv'):
    """
    chain - string (Either 'bsc' or 'avax')
    start_block - integer first block to scan
    end_block - integer last block to scan
    contract_address - the address of the deployed contract

	This function reads "Deposit" events from the specified contract, 
	and writes information about the events to the file "deposit_logs.csv"
    """
    if chain == 'avax':
        api_url = f"https://api.avax-test.network/ext/bc/C/rpc" #AVAX C-chain testnet

    if chain == 'bsc':
        api_url = f"https://data-seed-prebsc-1-s1.binance.org:8545/" #BSC testnet

    if chain in ['avax','bsc']:
        w3 = Web3(Web3.HTTPProvider(api_url))
        # inject the poa compatibility middleware to the innermost layer
        w3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)
    else:
        w3 = Web3(Web3.HTTPProvider(api_url))

    DEPOSIT_ABI = json.loads('[ { "anonymous": false, "inputs": [ { "indexed": true, "internalType": "address", "name": "token", "type": "address" }, { "indexed": true, "internalType": "address", "name": "recipient", "type": "address" }, { "indexed": false, "internalType": "uint256", "name": "amount", "type": "uint256" } ], "name": "Deposit", "type": "event" }]')
    contract = w3.eth.contract(address=contract_address, abi=DEPOSIT_ABI)

    arg_filter = {}

    if start_block == "latest":
        start_block = w3.eth.get_block_number()
    if end_block == "latest":
        end_block = w3.eth.get_block_number()

    if end_block < start_block:
        print( f"Error end_block < start_block!" )
        print( f"end_block = {end_block}" )
        print( f"start_block = {start_block}" )

    if start_block == end_block:
        print( f"Scanning block {start_block} on {chain}" )
    else:
        print( f"Scanning blocks {start_block} - {end_block} on {chain}" )

    # Collect all deposit events before writing them to the CSV file.
    rows = []

    def record_events(events):
        """Extract the four required fields from each Deposit event."""
        for event in events:
            rows.append({
                'transactionHash': event['transactionHash'].hex(),
                'token': event['args']['token'],
                'recipient': event['args']['recipient'],
                'amount': event['args']['amount']
            })

    # Query historical logs directly using eth_getLogs.
    # Use batches of up to 30 blocks to limit RPC requests.
    for first in range(start_block, end_block + 1, 30):
        last = min(first + 29, end_block)
        events = contract.events.Deposit.get_logs(
            from_block=first,
            to_block=last,
            argument_filters=arg_filter
        )
        record_events(events)

    # Write the results, preserving existing logs and avoiding repeated rows.
    columns = ['transactionHash', 'token', 'recipient', 'amount']
    df = pd.DataFrame(rows, columns=columns)
    path = Path(eventfile)
    if path.exists() and path.stat().st_size > 0:
        previous = pd.read_csv(path, dtype={'amount': str})
        df = pd.concat([previous, df], ignore_index=True)
        df['amount'] = df['amount'].astype(str)
        df = df.drop_duplicates()
    df.to_csv(path, index=False)