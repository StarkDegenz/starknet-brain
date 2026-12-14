// Devnet-only stateless multicall fixture. No funds, no authentication, never publish.
#[starknet::contract]
mod Relay {
    use starknet::{SyscallResultTrait, syscalls::call_contract_syscall};
    #[storage]
    struct Storage {}
    #[external(v0)]
    fn __execute__(self: @ContractState, calls: Array<starknet::account::Call>) {
        for call in calls {
            call_contract_syscall(call.to, call.selector, call.calldata).unwrap_syscall();
        };
    }
}
