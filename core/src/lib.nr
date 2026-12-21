// Fixed-length Poseidon2 sponge, rate 3, length IV = 3 * 2^64.
pub fn hash(tag: Field, a: Field, b: Field) -> Field {
    std::hash::poseidon2_permutation([tag, a, b, 55340232221128654848])[0]
}
