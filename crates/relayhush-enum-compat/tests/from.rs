use from_variants::FromVariants;
#[derive(FromVariants, Debug, PartialEq)]
enum Event<T>
where
    T: PartialEq,
{
    Message(T),
    Unit,
    #[from_variants(skip)]
    Opaque(T),
}
#[derive(FromVariants, Debug, PartialEq)]
enum Error {
    Name(String),
    Number(u32),
    Close,
}
#[test]
fn arbitrary_variant_names_generics_and_skip_work_without_changing_the_original_enum() {
    assert_eq!(Event::from("hello"), Event::Message("hello"));
    assert_eq!(Error::from(8u32), Error::Number(8));
    assert_eq!(
        Error::from(String::from("test")),
        Error::Name("test".into())
    );
    assert_ne!(Event::Opaque(2), Event::Unit);
    assert_ne!(Error::Close, Error::Number(0));
}
