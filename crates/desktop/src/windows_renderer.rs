//! Explicit Windows DX12 renderer policy for the opt-in native build. No driver installation.
use eframe::wgpu::{Adapter, Backend, Backends, DeviceType, Dx12Compiler, Surface};

fn rank(kind: DeviceType) -> u8 {
    match kind {
        DeviceType::DiscreteGpu => 0,
        DeviceType::IntegratedGpu => 1,
        DeviceType::VirtualGpu => 2,
        DeviceType::Other => 3,
        DeviceType::Cpu => 4,
    }
}
fn select(adapters: &[Adapter], surface: Option<&Surface<'_>>) -> Result<Adapter, String> {
    adapters
        .iter()
        .filter(|a| {
            a.get_info().backend == Backend::Dx12
                && surface.is_none_or(|s| a.is_surface_supported(s))
        })
        .min_by_key(|a| rank(a.get_info().device_type))
        .cloned()
        .ok_or_else(|| {
            "No surface-compatible DX12 graphics adapter (including system software adapter)".into()
        })
}
pub fn configure(options: &mut eframe::NativeOptions) {
    let mut setup = eframe::egui_wgpu::WgpuSetupCreateNew::default();
    setup.instance_descriptor.backends = Backends::DX12;
    setup
        .instance_descriptor
        .backend_options
        .dx12
        .shader_compiler = Dx12Compiler::Fxc;
    setup.native_adapter_selector = Some(std::sync::Arc::new(select));
    options.renderer = eframe::Renderer::Wgpu;
    options.wgpu_options.wgpu_setup = setup.into();
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn hardware_first_software_allowed_and_no_other_backend() {
        assert!(rank(DeviceType::DiscreteGpu) < rank(DeviceType::IntegratedGpu));
        assert!(rank(DeviceType::IntegratedGpu) < rank(DeviceType::Cpu));
        assert!(select(&[], None).is_err());
        let mut options = eframe::NativeOptions::default();
        configure(&mut options);
        assert_eq!(options.renderer, eframe::Renderer::Wgpu);
        let eframe::egui_wgpu::WgpuSetup::CreateNew(setup) = options.wgpu_options.wgpu_setup else {
            panic!("unexpected external device")
        };
        assert_eq!(setup.instance_descriptor.backends, Backends::DX12);
        assert!(matches!(
            setup
                .instance_descriptor
                .backend_options
                .dx12
                .shader_compiler,
            Dx12Compiler::Fxc
        ));
    }
}
