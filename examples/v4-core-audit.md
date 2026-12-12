1. Scope map

- **In scope:** UNSUPPORTED. The corpus contains no scope list, asset list, or severity table. The only policy text is: `Bug bounty details can be found in https://uniswap.org/bug-bounty`
- **Explicitly excluded:** UNSUPPORTED. No exclusion list is present in the corpus.
- **In-scope entry points reachable by an unprivileged caller:** UNSUPPORTED for “in-scope”. Source-level reachability, not a bounty-scope determination: an unprivileged caller can call `initialize`, `unlock`, `sync`, the ERC6909 methods, `extsload`, and `exttload`. Actions such as `take`, `settle`, `clear`, `mint`, and `burn` are gated by `onlyWhenUnlocked` and require going through `unlock`. `updateDynamicLPFee` is hook-only; `setProtocolFee` and `collectProtocolFees` are controller-only.
- The policy contact line is also only a pointer: `Please contact us through the bug bounty https://uniswap.org/bug-bounty or directly via [security@uniswap.org](mailto:security@uniswap.org)`

2. Cross-file invariants

- **I1 — Unlock exclusivity and zero-delta exit.** A top-level `unlock` is non-reentrant and cannot return while any accounted currency delta is nonzero; the transient lock is held across the callback and cleared afterward. Files: `src/PoolManager.sol`, `src/libraries/Lock.sol`, `src/libraries/NonzeroDeltaCount.sol`. Evidence: `if (NonzeroDeltaCount.read() != 0) CurrencyNotSettled.selector.revertWith();`; `tstore(IS_UNLOCKED_SLOT, true)`; `count := tload(NONZERO_DELTA_COUNT_SLOT)`

- **I2 — Core and external delta readers use the same transient slot.** The slot computed by `CurrencyDelta` for `(target, currency)` must equal the slot computed by `TransientStateLibrary.currencyDelta`, so external assertions observe exactly what `_accountDelta` writes. Files: `src/libraries/CurrencyDelta.sol`, `src/libraries/TransientStateLibrary.sol`, `src/PoolManager.sol`. Evidence: `hashSlot := keccak256(0, 64)`; `key := keccak256(0, 64)`; `(int256 previous, int256 next) = currency.applyDelta(target, delta);`

- **I3 — Synced currency and reserves form one checkpoint.** A synced currency and its reserve value are written together; `settle` reads them as a pair, computes paid from the live balance, and resets the currency; protocol-fee collection must not transfer the currently synced non-native currency. Files: `src/libraries/CurrencyReserves.sol`, `src/PoolManager.sol`, `src/ProtocolFees.sol`. Evidence: `tstore(RESERVES_OF_SLOT, value)`; `paid = reservesNow - reservesBefore;`; `if (!currency.isAddressZero() && CurrencyReserves.getSyncedCurrency() == currency) {`

- **I4 — Hook deltas are conserved.** A hook-returned delta is subtracted from the caller’s delta and separately accounted to the hook address, so the sum of caller and hook accounting is preserved. Files: `src/libraries/Hooks.sol`, `src/PoolManager.sol`, `src/types/BalanceDelta.sol`. Evidence: `callerDelta = callerDelta - hookDelta;`; `_accountPoolBalanceDelta(key, hookDelta, address(key.hooks));`; `res0 := sub(a0, b0);`

- **I5 — Tick bitmap and tick gross liquidity stay consistent.** A tick’s bitmap bit is set exactly while its gross liquidity is nonzero; when the last liquidity leaves, tick data is cleared and the bitmap bit is flipped off. Files: `src/libraries/Pool.sol`, `src/libraries/TickBitmap.sol`. Evidence: `flipped = (liquidityGrossAfter == 0) != (liquidityGrossBefore == 0);`; `clearTick(self, tickLower);`; `sstore(slot, xor(sload(slot), shl(and(tick, 0xff), 1)))`

- **I6 — Pool liquidity equals active position liquidity.** `Pool.State.liquidity` is the in-range sum and is updated both on position changes and on swap tick crossings, within the `LiquidityMath` bounds. Files: `src/libraries/Pool.sol`, `src/libraries/Position.sol`, `src/libraries/LiquidityMath.sol`. Evidence: `result.liquidity = LiquidityMath.addDelta(result.liquidity, liquidityNet);`; `self.liquidity = LiquidityMath.addDelta(liquidity, liquidityDelta);`; `if shr(128, z) {`

- **I7 — Fee-growth-inside is mirrored externally.** `StateLibrary.getFeeGrowthInside` uses the same inside/outside cases and unchecked modular arithmetic as `Pool.getFeeGrowthInside`, whose result `Position.update` consumes. Files: `src/libraries/Pool.sol`, `src/libraries/StateLibrary.sol`, `src/libraries/Position.sol`. Evidence: `feeGrowthInside0X128 = self.feeGrowthGlobal0X128 - lower.feeGrowthOutside0X128 - upper.feeGrowthOutside0X128;`; `feeGrowthInside0X128 = feeGrowthGlobal0X128 - lowerFeeGrowthOutside0X128 - upperFeeGrowthOutside0X128;`; `feesOwed0 = FullMath.mulDiv(feeGrowthInside0X128 - self.feeGrowthInside0LastX128, liquidity, FixedPoint128.Q128);`

- **I8 — Slot0 packing offsets match external decoding.** The bit offsets used to pack `Slot0` are the same offsets `StateLibrary.getSlot0` uses to unpack sqrtPrice, tick, protocolFee, and lpFee. Files: `src/types/Slot0.sol`, `src/libraries/StateLibrary.sol`, `test/types/Slot0.t.sol`. Evidence: `uint8 internal constant TICK_OFFSET = 160;`; `tick := signextend(2, shr(160, data))`; `assertEq(_slot0.lpFee(), lpFee);`

3. Coverage gaps

- **I1 is not pinned by a test.** Nearest test: `test_unlock_EmitsCorrectId` in `test/PoolManager.t.sol`, using `PoolEmptyUnlockTest`. It asserts only the callback event from an empty callback. It does not assert that a callback returning with an open delta reverts with `CurrencyNotSettled`, nor that the lock is not released in that case.

- **I4 is not pinned for the simultaneous before/after hook case.** Nearest tests: `test_fuzz_swap_beforeSwap_returnsDeltaSpecified` and `test_swap_afterSwapFeeOnUnspecified_exactInput` in `test/CustomAccounting.t.sol`. The first exercises a beforeSwap specified delta with no afterSwap delta; the second exercises an afterSwap unspecified delta with no beforeSwap delta. Neither asserts conservation when both hook deltas are nonzero in one swap.

- **I5 is not pinned end-to-end.** Nearest tests: `testTick_update_flipsFromNonzeroToZero` in `test/Tick.t.sol` and `test_fuzz_flipTick` in `test/libraries/TickBitmap.t.sol`. The first asserts `liquidityGrossAfter == 0` but not the bitmap bit; the second tests the bitmap alone. No test asserts that removing the last liquidity through `Pool.modifyLiquidity` clears the corresponding bitmap bit.

4. Triage hypotheses

- **HYPOTHESIS (rank 1): Cumulative fees can exceed the `int128` cast and lock a position.** Cross-file interaction: `Pool.donate` can raise `feeGrowthGlobal` across calls, `Position.update` returns `uint256` fees owed, and only `Pool.modifyLiquidity` narrows them into `BalanceDelta` via `SafeCast`. Single-file review of `Pool.sol` would see an ordinary cast; `Position.sol` shows the unbounded source; the test’s own bound shows the failure mode was encountered. Quote: `feeDelta = toBalanceDelta(feesOwed0.toInt128(), feesOwed1.toInt128());` Nearest test bound: `feeRevenue0 = uint128(bound(feeRevenue0, 0, type(uint128).max / 3));`

- **HYPOTHESIS (rank 2): `collectProtocolFees` can run while unlocked for an unsynced currency.** Cross-file interaction: `IProtocolFees` documents that unlocked collection reverts, `ProtocolFees` only rejects a synced non-native currency, and `PoolManager` supplies `_isUnlocked` but `ProtocolFees` never calls it. Single-file review of `ProtocolFees.sol` shows an unused abstract hook; the interface and the `PoolManager` override are needed to see the missing gate. Quote: `/// @dev This will revert if the contract is unlocked` Implementation quote: `if (!currency.isAddressZero() && CurrencyReserves.getSyncedCurrency() == currency) {`

- **HYPOTHESIS (rank 3): Hook-return copying under-allocates the free-memory pointer by 32 bytes.** Cross-file interaction: `Hooks.callHook` copies arbitrary returndata and advances the free-memory pointer by the padded returndata size without the length word; `ParseBytes` then reads selector/delta/fee at fixed offsets from the same buffer. Single-file review of `Hooks.sol` makes the allocator line look routine; `ParseBytes.sol` supplies the offsets; current call sites parse before any further allocation, so impact depends on call ordering. Quote: `mstore(0x40, add(result, and(add(returndatasize(), 0x3f), not(0x1f))))` Parse quote: `lpFee := mload(add(result, 0x60))`

- **HYPOTHESIS (rank 4): A token callback can reenter `sync` and reset the settlement checkpoint.** Cross-file interaction: `sync` is permissionless during an unlock and writes the transient currency/reserve checkpoint; `_settle` trusts that checkpoint and computes `paid` from the live balance; an ERC20 callback during a transfer can call `sync` again. Single-file review of `PoolManager.sync` looks harmless; `CurrencyReserves` shows the reset and `Currency.transfer` shows the token-call boundary. Quote: `function sync(Currency currency) external {` and `paid = reservesNow - reservesBefore;`

5. What retrieval would have missed

- **H1 required co-presence of `src/libraries/Pool.sol`, `src/libraries/Position.sol`, `src/libraries/SafeCast.sol`, and `test/CustomAccounting.t.sol`.** Only together do the uint256 fee source, the int128 narrowing, and the test’s deliberate bound align.

- **H2 required co-presence of `src/interfaces/IProtocolFees.sol`, `src/ProtocolFees.sol`, `src/PoolManager.sol`, and `src/libraries/Lock.sol`.** The documented lock condition, the missing implementation check, the unused `_isUnlocked` override, and the transient lock semantics are in four different files.

- **H3 required co-presence of `src/libraries/Hooks.sol`, `src/libraries/ParseBytes.sol`, and `src/PoolManager.sol`.** The allocator line, the fixed parsing offsets, and the call ordering that currently prevents clobbering cannot be judged from any one file.

---
Packed 144 files / 812,916 chars in one subq-savant-1.4 request. Usage: {'prompt_tokens': 213660, 'completion_tokens': 42147, 'total_tokens': 255807, 'prompt_tokens_details': {'cached_tokens': 213632}, 'completion_tokens_details': {'reasoning_tokens': 39563}}. Quote verification: 22/22 verbatim quotes found in corpus.