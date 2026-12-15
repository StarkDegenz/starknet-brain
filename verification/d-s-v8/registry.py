"""Read-only check of the three D-S facts on Starknet Sepolia."""
import json, urllib.request, sys
url = sys.argv[1] if len(sys.argv)>1 else 'https://starknet-sepolia-rpc.publicnode.com'
contract = '0x04413ada53a14c9b832eb7e0d6fe88f1a30b700c4b46baf38f31cc2ada397e55'
def query(method, params):
    body = json.dumps(dict(id=1,jsonrpc='2.0',method='starknet_'+method,params=params)).encode()
    req = urllib.request.Request(url, body, {'Content-Type':'application/json','User-Agent':'DS-V8/1'})
    with urllib.request.urlopen(req, timeout=30) as reply:
        return json.load(reply)['result']
if int(query('chainId',[]),16) != int.from_bytes(b'SN_SEPOLIA','big'):
    sys.exit('Wrong chain')
def read(selector):
    call = dict(contract_address=contract,entry_point_selector=selector,calldata=[fact])
    return [int(x,16) for x in query('call',[call,'latest'])]
facts = ['0x596fdd2680b15e4d4f5b82f1c09dfc5f726d16c4b645fc853f19a7a8d9d86ff', '0xdaffed00f09aaf721f53e8759d4ae9b6836d1d24ca5ad19154913b3d1cbc35', '0x1795d3e25925b2a9e46f1eb85f530aee34556275e89189e73018e714b77c73f']
failed=False
for fact in facts:
    if read('0x12bdcdf77b427b9ced2044c219d46c6fe24bf2f5829746d4a8ba56937fac957') != [1]:
        print('Unregistered',fact)
        failed=True
        continue
    record = read('0x14004e87426d74a973d9954e388f95896f74fe4c604ee4f48667802be5a7be7')
    if record != [96,70,1,26,1]:
        sys.exit('Unexpected verification record')
    print('SN_SEPOLIA verified', fact, record)
if failed: sys.exit(1)
