"""MJCF XML scene builder for palletizing simulation.

Generates MuJoCo XML for single-box and multi-box pattern scenes.
Pallet is fixed (no freejoint), boxes are dynamic (freejoint).
"""

from src.models.box import Box
from src.models.pallet import Pallet
from src.models.placement import PatternResult
from src.utils.coords import orientation_to_quat

# Cardboard brown tones: alternating light/dark per layer for overlap visibility
# Matches NiceGUI BOX_COLOR (#c8a06e) base, with ±20% brightness steps per layer
MUJOCO_LAYER_COLORS = [
    "0.784 0.627 0.431 1",  # L0: base cardboard
    "0.630 0.500 0.340 1",  # L1: darker brown
    "0.850 0.700 0.490 1",  # L2: lighter tan
    "0.560 0.440 0.300 1",  # L3: dark brown
    "0.900 0.750 0.530 1",  # L4: light tan
    "0.500 0.390 0.260 1",  # L5: darkest
    "0.820 0.670 0.460 1",  # L6: warm tan
    "0.580 0.460 0.310 1",  # L7: medium dark
]


def _pallet_mjcf(pallet: Pallet) -> str:
    """Generate pallet body XML with X/Y slide joints for shake testing.

    Slide joints (damping=50, zeta≈0.065) allow the pallet to transmit
    vibration to stacked boxes via contact friction, matching real-world
    forklift and transport vibration propagation. Light damping ensures
    sufficient energy transfer for pattern discrimination.
    """
    phx, phy, phz = pallet.mujoco_half_size()
    center_z = phz
    return (
        f'    <body name="pallet" pos="0 0 {center_z:.4f}">\n'
        f'      <joint name="pallet_x" type="slide" axis="1 0 0"'
        f' damping="50" stiffness="5000" limited="true" range="-0.02 0.02"/>\n'
        f'      <joint name="pallet_y" type="slide" axis="0 1 0"'
        f' damping="50" stiffness="5000" limited="true" range="-0.02 0.02"/>\n'
        f'      <geom type="box" size="{phx} {phy} {phz}"'
        f' mass="30" rgba="0.6 0.4 0.2 1"/>\n'
        f"    </body>"
    )


def _box_mjcf(
    name: str,
    box: Box,
    x: float,
    y: float,
    z_center: float,
    quat: tuple[float, float, float, float] = (1, 0, 0, 0),
    rgba: str = "0.3 0.5 0.8 1",
) -> str:
    """Generate a dynamic box body XML (with freejoint)."""
    bhx, bhy, bhz = box.mujoco_half_size()
    quat_str = f"{quat[0]:.6f} {quat[1]:.6f} {quat[2]:.6f} {quat[3]:.6f}"
    cog = box.cog_offset_m()
    inertial_line = ""
    if cog != (0.0, 0.0, 0.0):
        # MuJoCo requires diaginertia when <inertial> is explicit
        m = box.weight_kg
        ixx = m / 3.0 * (bhy**2 + bhz**2)
        iyy = m / 3.0 * (bhx**2 + bhz**2)
        izz = m / 3.0 * (bhx**2 + bhy**2)
        inertial_line = (
            f'      <inertial pos="{cog[0]:.6f} {cog[1]:.6f} {cog[2]:.6f}"'
            f' mass="{m}" diaginertia="{ixx:.6f} {iyy:.6f} {izz:.6f}"/>\n'
        )
    # When <inertial> is explicit, omit mass from <geom> to avoid double-mass error
    mass_attr = "" if inertial_line else f' mass="{box.weight_kg}"'
    return (
        f'    <body name="{name}" pos="{x:.4f} {y:.4f} {z_center:.4f}"'
        f' quat="{quat_str}">\n'
        f'      <freejoint name="{name}_joint"/>\n'
        f"{inertial_line}"
        f'      <geom type="box" size="{bhx} {bhy} {bhz}"'
        f'{mass_attr} friction="{box.friction} 0.005 0.001"'
        f' rgba="{rgba}"/>\n'
        f"    </body>"
    )


def _mjcf_wrapper(bodies: str, iso_view_z: float = 2.5) -> str:
    """Wrap body XML in full MJCF document.

    Args:
        bodies: XML body elements.
        iso_view_z: Height of iso_view camera (dynamic per stack height).
    """
    return (
        '<mujoco model="palletizing">\n'
        '  <option gravity="0 0 -9.81" timestep="0.002" solver="Newton"\n'
        '          cone="elliptic" impratio="1"/>\n'
        "  <default>\n"
        '    <geom solref="0.001 1" solimp="0.99 0.99 0.01"/>\n'
        "  </default>\n"
        "  <worldbody>\n"
        '    <light pos="0 0 5" dir="0 0 -1" diffuse="0.3 0.3 0.3" ambient="0.6 0.6 0.6" specular="0 0 0"/>\n'
        '    <light pos="3 -3 3" dir="-0.5 0.5 -0.5" diffuse="0.2 0.2 0.2" specular="0 0 0"/>\n'
        '    <light pos="-3 3 3" dir="0.5 -0.5 -0.5" diffuse="0.2 0.2 0.2" specular="0 0 0"/>\n'
        '    <geom name="ground" type="plane" size="2 2 0.01"/>\n'
        '    <camera name="top_view" pos="0 0 3" euler="0 0 0"/>\n'
        f'    <camera name="iso_view" pos="1.3 -1.3 {iso_view_z:.2f}"'
        ' xyaxes="0.707 0.707 0 -0.408 0.408 0.816"/>\n'
        f"{bodies}\n"
        "  </worldbody>\n"
        "</mujoco>"
    )


def build_single_box_scene(
    box: Box,
    pallet: Pallet,
    drop_height_m: float = 0.5,
) -> str:
    """Build MJCF for a single box drop test.

    Box starts above the pallet at drop_height_m and falls under gravity.
    """
    pallet_top_z = pallet.height_mm / 1000
    _, _, bhz = box.mujoco_half_size()
    box_center_z = pallet_top_z + drop_height_m + bhz

    pallet_xml = _pallet_mjcf(pallet)
    box_xml = _box_mjcf("box_0", box, 0.0, 0.0, box_center_z)

    return _mjcf_wrapper(f"{pallet_xml}\n{box_xml}")


def _alternating_rgba(layer: int, box_index_in_layer: int, is_rotated: bool) -> str:
    """Generate alternating brightness RGBA for VLM visual differentiation.

    Even/odd boxes get ±15% brightness variation within same layer color.
    ROTATED_90 boxes get additional -10% brightness to show orientation.
    """
    base = MUJOCO_LAYER_COLORS[layer % len(MUJOCO_LAYER_COLORS)]
    r, g, b, a = (float(x) for x in base.split())
    factor = 1.15 if box_index_in_layer % 2 == 0 else 0.85
    if is_rotated:
        factor *= 0.90
    r = min(1.0, r * factor)
    g = min(1.0, g * factor)
    b = min(1.0, b * factor)
    return f"{r:.3f} {g:.3f} {b:.3f} {a}"


def build_pattern_scene(box: Box, pallet: Pallet, result: PatternResult) -> str:
    """Build MJCF for a complete pattern with multiple boxes.

    Each box is placed at its PatternResult position. No drop — boxes start
    at their intended positions for stability testing. Per-box alternating
    brightness helps VLM distinguish individual boxes and orientations.
    """
    _, _, bhz = box.mujoco_half_size()
    bodies = _pallet_mjcf(pallet)

    # Track box index within each layer for alternating color
    layer_counters: dict[int, int] = {}
    max_z = 0.0
    for i, placement in enumerate(result.placements):
        z_center = placement.z_center_m(bhz)
        max_z = max(max_z, z_center)
        quat = orientation_to_quat(placement.orientation)
        layer_idx = layer_counters.get(placement.layer, 0)
        layer_counters[placement.layer] = layer_idx + 1
        is_rotated = placement.orientation == "ROTATED_90"
        color = _alternating_rgba(placement.layer, layer_idx, is_rotated)
        body = _box_mjcf(
            f"box_{i}",
            box,
            placement.x_m,
            placement.y_m,
            z_center,
            quat,
            color,
        )
        bodies += f"\n{body}"

    # Dynamic iso_view camera height based on stack height
    stack_height = max_z + bhz if max_z > 0 else 0.5
    cam_z = max(stack_height * 1.2 + 0.3, 1.8)

    return _mjcf_wrapper(bodies, iso_view_z=cam_z)
