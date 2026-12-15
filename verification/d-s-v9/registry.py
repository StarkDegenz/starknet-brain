"""Read-only check of the two D-S facts on Starknet Sepolia."""
import json, urllib.request, sys
url = sys.argv[1] if len(sys.argv)>1 else 'https://starknet-sepolia-rpc.publicnode.com'
contract = '0x04413ada53a14c9b832eb7e0d6fe88f1a30b700c4b46baf38f31cc2ada397e55'
def query(method, params):
    body = json.dumps(dict(id=1,jsonrpc='2.0',method='starknet_'+method,params=params)).encode()
    req = urllib.request.Request(url, body, {'Content-Type':'application/json','User-Agent':'DS-V9/1'})
    with urllib.request.urlopen(req, timeout=30) as reply:
        return json.load(reply)['result']
if int(query('chainId',[]),16) != int.from_bytes(b'SN_SEPOLIA','big'):
    sys.exit('Wrong chain')
def read(selector):
    call = dict(contract_address=contract,entry_point_selector=selector,calldata=[fact])
    return [int(x,16) for x in query('call',[call,'latest'])]
facts = ['0x31b3535b4ff20b447308196a588f1049772426707b48c5a821650b5bae9aab0', '0x28a38443b327dfe99efe50738c63c4bb264f454883f4b0672e4ec13cd4fb89e']
failed=False
for fact in facts:
    if read('0x12bdcdf77b427b9ced2044c219d46c6fe24bf2f5829746d4a8ba56937fac957') != [1]:
        print('Unregistered',fact)
        failed=True
        continue
    record = read('0x14004e87426d74a973d9954e388f95896f74fe4c604ee4f48667802be5a7be7')
    if record != [96,35,2,26,1]:
        sys.exit('Unexpected verification record')
    print('SN_SEPOLIA verified', fact, record)
if failed: sys.exit(1)
