use rand::Rng;
use serde::Serialize;

#[derive(Serialize)]
struct Demo {
    n: u32,
}

fn main() {
    let mut rng = rand::thread_rng();
    let demo = Demo { n: rng.gen() };
    println!("{}", demo.n);
}
