global DEPTH: u32 = 4;

fn main(
    scope: pub Field,
    choice: pub bool,
    secret: Field,
    siblings: [Field; DEPTH],
    right: [bool; DEPTH],
) -> pub [Field; 3] {
    assert(secret != 0);
    let mut node = protocol::hash(1, secret, 0);
    for i in 0..DEPTH {
        // One conditional swap, one compression per level.
        let left = if right[i] { siblings[i] } else { node };
        let other = node + siblings[i] - left;
        node = protocol::hash(2, left, other);
    }
    let nullifier = protocol::hash(3, secret, scope);
    let binding = protocol::hash(4 + choice as Field, secret, scope);
    [node, nullifier, binding]
}

#[test]
fn choice_changes_binding_only() {
    let no = main(123, false, 2, [0; DEPTH], [false; DEPTH]);
    let yes = main(123, true, 2, [0; DEPTH], [false; DEPTH]);
    assert(no[0] == yes[0]);
    assert(no[1] == yes[1]);
    assert(no[2] != yes[2]);
}

#[test]
fn direction_matters() {
    let a = main(123, true, 2, [0; DEPTH], [false; DEPTH]);
    let b = main(123, true, 2, [0; DEPTH], [true; DEPTH]);
    assert(a[0] != b[0]);
    assert(a[1] == b[1]);
}

#[test(should_fail)]
fn reject_zero_secret() {
    let _result = main(123, true, 0, [0; DEPTH], [false; DEPTH]);
}
