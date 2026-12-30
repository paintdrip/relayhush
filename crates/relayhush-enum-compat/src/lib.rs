//! Relayhush's independent source-only derive for the two pinned LiveKit data-crate use sites.
//! It generates `From<T>` for each single-field tuple variant, leaving units and explicitly
//! skipped variants unchanged. No source from the original crates is incorporated.
//!
//! ```compile_fail
//! use from_variants::FromVariants;
//! #[derive(FromVariants)] enum Unsupported { Pair(u8, u16) }
//! ```
use proc_macro::TokenStream;
use quote::quote;
use syn::{Data, DeriveInput, Fields, parse_macro_input};

#[proc_macro_derive(FromVariants, attributes(from_variants))]
pub fn derive_conversions(tokens: TokenStream) -> TokenStream {
    let input = parse_macro_input!(tokens as DeriveInput);
    expand(input).unwrap_or_else(|e| e.into_compile_error().into())
}
fn expand(input: DeriveInput) -> syn::Result<TokenStream> {
    let name = &input.ident;
    let Data::Enum(data) = input.data else {
        return Err(syn::Error::new_spanned(name, "expected enum"));
    };
    let (params, args, where_clause) = input.generics.split_for_impl();
    let mut output = quote! {};
    for variant in data.variants {
        let mut skip = false;
        for attr in variant
            .attrs
            .iter()
            .filter(|a| a.path().is_ident("from_variants"))
        {
            attr.parse_nested_meta(|meta| {
                if meta.path.is_ident("skip") && !skip {
                    skip = true;
                    Ok(())
                } else {
                    Err(meta.error("only one skip annotation is supported"))
                }
            })?;
        }
        if skip || matches!(variant.fields, Fields::Unit) {
            continue;
        }
        let Fields::Unnamed(fields) = &variant.fields else {
            return Err(syn::Error::new_spanned(
                variant.ident,
                "use a single tuple field or explicitly skip this variant",
            ));
        };
        if fields.unnamed.len() != 1 {
            return Err(syn::Error::new_spanned(
                variant.ident,
                "use a single tuple field or explicitly skip this variant",
            ));
        }
        let ty = &fields.unnamed[0].ty;
        let tag = &variant.ident;
        output.extend(quote!{impl #params ::core::convert::From<#ty> for #name #args #where_clause {fn from(value:#ty)->Self{ Self::#tag(value) }}});
    }
    Ok(output.into())
}
