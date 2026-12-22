"""
Unified Handler Registry for blender-kit v4.3.
Exports NATIVE_HANDLER_MAP (all 38 kit_* RPC command handlers: 20 creation/rig/audit/export
+ 4 vision/introspection + 4 optional Meshy/Tripo AI extensions + 7 reference matching / AI cleanup
+ 3 object pipeline: sculpt, theme look, object motion)
and legacy aliases.
"""
try:
    from .session_store import (
        resolve_session_dir,
        mirror_state_to_blend,
        restore_state_from_blend,
        verify_lease,
        atomic_context_guard,
        kit_checkpoint,
        ensure_checkpoint,
        kit_session_manage,
    )
    from .modeling_subd import (
        kit_create_primitive,
        mesh_create_part,
        kit_bmesh_edit,
        kit_subd_and_loops,
        kit_modifier,
        kit_curve_tube,
        kit_transform_and_assemble,
    )
    from .target_compile import (
        kit_clean_and_strip_shells,
        mesh_clean_and_strip_shells,
        kit_optimize_quads_to_tris,
        topo_optimize_quads_to_tris,
        kit_compile_target,
        kit_export_asset,
    )
    from .node_graphs import (
        kit_uv_unwrap,
        kit_material_preset,
        kit_bake_maps,
        kit_add_gleam_effect,
        surface_add_gleam_effect,
        kit_node_graph_build,
    )
    from .rigging_anim import (
        kit_rig_build_armature,
        kit_pro_motion,
        anim_pro_motion,
    )
    from .audits import kit_audit_run_isolated
    from .vision_inspect import (
        kit_get_scene_info,
        kit_get_object_info,
        kit_look,
        kit_execute_code,
    )
    from .ai_extensions import (
        kit_ai_status,
        kit_generate_3d_start,
        kit_generate_3d_status,
        kit_generate_3d_import,
    )
    from .reference_match import (
        kit_ref_measure,
        kit_ref_setup,
        kit_mesh_from_silhouettes,
        kit_loft_sections,
        kit_render_mask_compare,
        kit_reduce_to_budget,
        kit_material_recolor,
    )
    from .object_pipeline import (
        kit_sculpt,
        kit_theme_look,
        kit_object_motion,
    )
except ImportError:
    from session_store import (
        resolve_session_dir,
        mirror_state_to_blend,
        restore_state_from_blend,
        verify_lease,
        atomic_context_guard,
        kit_checkpoint,
        ensure_checkpoint,
        kit_session_manage,
    )
    from modeling_subd import (
        kit_create_primitive,
        mesh_create_part,
        kit_bmesh_edit,
        kit_subd_and_loops,
        kit_modifier,
        kit_curve_tube,
        kit_transform_and_assemble,
    )
    from target_compile import (
        kit_clean_and_strip_shells,
        mesh_clean_and_strip_shells,
        kit_optimize_quads_to_tris,
        topo_optimize_quads_to_tris,
        kit_compile_target,
        kit_export_asset,
    )
    from node_graphs import (
        kit_uv_unwrap,
        kit_material_preset,
        kit_bake_maps,
        kit_add_gleam_effect,
        surface_add_gleam_effect,
        kit_node_graph_build,
    )
    from rigging_anim import (
        kit_rig_build_armature,
        kit_pro_motion,
        anim_pro_motion,
    )
    from audits import kit_audit_run_isolated
    from vision_inspect import (
        kit_get_scene_info,
        kit_get_object_info,
        kit_look,
        kit_execute_code,
    )
    from ai_extensions import (
        kit_ai_status,
        kit_generate_3d_start,
        kit_generate_3d_status,
        kit_generate_3d_import,
    )
    from reference_match import (
        kit_ref_measure,
        kit_ref_setup,
        kit_mesh_from_silhouettes,
        kit_loft_sections,
        kit_render_mask_compare,
        kit_reduce_to_budget,
        kit_material_recolor,
    )
    from object_pipeline import (
        kit_sculpt,
        kit_theme_look,
        kit_object_motion,
    )

NATIVE_HANDLER_MAP = {
    "kit_session_manage": kit_session_manage,
    "kit_checkpoint": kit_checkpoint,
    "kit_create_primitive": kit_create_primitive,
    "kit_bmesh_edit": kit_bmesh_edit,
    "kit_subd_and_loops": kit_subd_and_loops,
    "kit_compile_target": kit_compile_target,
    "kit_transform_and_assemble": kit_transform_and_assemble,
    "kit_modifier": kit_modifier,
    "kit_curve_tube": kit_curve_tube,
    "kit_node_graph_build": kit_node_graph_build,
    "kit_uv_unwrap": kit_uv_unwrap,
    "kit_material_preset": kit_material_preset,
    "kit_bake_maps": kit_bake_maps,
    "kit_add_gleam_effect": kit_add_gleam_effect,
    "kit_rig_build_armature": kit_rig_build_armature,
    "kit_pro_motion": kit_pro_motion,
    "kit_clean_and_strip_shells": kit_clean_and_strip_shells,
    "kit_optimize_quads_to_tris": kit_optimize_quads_to_tris,
    "kit_audit_run_isolated": kit_audit_run_isolated,
    "kit_export_asset": kit_export_asset,
    "kit_get_scene_info": kit_get_scene_info,
    "kit_get_object_info": kit_get_object_info,
    "kit_look": kit_look,
    "kit_execute_code": kit_execute_code,
    "kit_ai_status": kit_ai_status,
    "kit_generate_3d_start": kit_generate_3d_start,
    "kit_generate_3d_status": kit_generate_3d_status,
    "kit_generate_3d_import": kit_generate_3d_import,
    "kit_ref_measure": kit_ref_measure,
    "kit_ref_setup": kit_ref_setup,
    "kit_mesh_from_silhouettes": kit_mesh_from_silhouettes,
    "kit_loft_sections": kit_loft_sections,
    "kit_render_mask_compare": kit_render_mask_compare,
    "kit_reduce_to_budget": kit_reduce_to_budget,
    "kit_material_recolor": kit_material_recolor,
    "kit_sculpt": kit_sculpt,
    "kit_theme_look": kit_theme_look,
    "kit_object_motion": kit_object_motion,
}
