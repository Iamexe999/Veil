// Public tree construction only. Heap layout, root at 0, leaves at 15..30.
fn main(leaves: [Field; 16]) -> pub [Field; 31] {
    let mut nodes = [0; 31];
    for i in 0..16 {
        nodes[15 + i] = leaves[i];
    }
    for i in 0..15 {
        let j = 14 - i;
        nodes[j] = protocol::hash(2, nodes[2 * j + 1], nodes[2 * j + 2]);
    }
    nodes
}
