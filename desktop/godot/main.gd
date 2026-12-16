extends Node3D
## Desktop viewer: Gaussian splat courtyard + Pose2Sim mocap on a Mixamo mannequin.
## Everything is built from res://assets/scene.json (shared with the web viewer), so both
## versions use the same placement, lighting and credits. Godot and three.js are both
## Y-up right-handed, so positions/rotations transfer 1:1.

const OrbitCamera := preload("res://orbit_camera.gd")

var cfg: Dictionary
var anim: AnimationPlayer
var clips: PackedStringArray = []
var current := ""
var playing := false
var skeleton: Skeleton3D
var hips_idx := -1
var character: Node3D
var sun: DirectionalLight3D
var blob: Decal
var cam: Camera3D

var play_btn: Button
var scrub: HSlider
var time_lbl: Label
var clip_opt: OptionButton
var scrubbing := false


func _ready() -> void:
	cfg = JSON.parse_string(FileAccess.get_file_as_string("res://assets/scene.json"))
	_build_environment()
	_build_splat()
	_build_ground()
	_build_character()
	_build_camera()
	_build_ui()


# ------------------------------------------------------------------ scene
func _build_environment() -> void:
	var l: Dictionary = cfg.light
	var env := Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color("#c9d3df")
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(l.sky_color).lerp(Color(l.ground_color), 0.35)
	env.ambient_light_energy = float(l.hemi_intensity) * 0.6
	env.tonemap_mode = Environment.TONE_MAPPER_LINEAR   # keep captured splat colours
	var we := WorldEnvironment.new()
	we.environment = env
	add_child(we)

	sun = DirectionalLight3D.new()
	sun.light_color = Color(l.sun_color)
	sun.light_energy = float(l.sun_intensity) * 0.55
	sun.shadow_enabled = true
	sun.shadow_blur = 1.5
	sun.directional_shadow_max_distance = 25.0
	var d := _v3(l.sun_direction).normalized()
	add_child(sun)
	sun.look_at_from_position(Vector3.ZERO, d, Vector3.UP if abs(d.y) < 0.99 else Vector3.FORWARD)


func _build_splat() -> void:
	var s: Dictionary = cfg.splat
	var node := GaussianSplatNode.new()
	node.name = "Courtyard"
	node.gaussian = load("res://assets/" + String(s.url).get_file())
	# Set the transform BEFORE entering the tree: GDGS only applies its default -180 deg Z
	# correction to nodes that enter with an identity orientation.
	var r := _v3(s.rotation_euler_deg)
	node.rotation_degrees = r
	node.scale = Vector3.ONE * float(s.scale)
	# GDGS stores the splats relative to their centroid; put that centroid back so the
	# transform in scene.json means the same thing as in the web viewer (raw file coordinates).
	var centre := _v3(s.gdgs_import_centre) if s.has("gdgs_import_centre") else Vector3.ZERO
	node.position = _v3(s.position) + node.basis * centre
	add_child(node)


func _build_ground() -> void:
	# Invisible shadow catcher on the reconstructed floor (y = 0)
	var plane := MeshInstance3D.new()
	var pm := PlaneMesh.new()
	pm.size = Vector2(40, 40)
	plane.mesh = pm
	plane.position.y = 0.002
	var sh := Shader.new()
	sh.code = """
shader_type spatial;
render_mode shadow_to_opacity, cull_disabled, depth_draw_never;
void fragment() { ALBEDO = vec3(0.0); }
"""
	var mat := ShaderMaterial.new()
	mat.shader = sh
	plane.material_override = mat
	plane.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(plane)

	# Soft contact shadow under the dancer (projected decal following the hips)
	blob = Decal.new()
	var g := Gradient.new()
	g.set_color(0, Color(0, 0, 0, 0.5))
	g.set_color(1, Color(0, 0, 0, 0))
	var gt := GradientTexture2D.new()
	gt.gradient = g
	gt.fill = GradientTexture2D.FILL_RADIAL
	gt.fill_from = Vector2(0.5, 0.5)
	gt.fill_to = Vector2(1.0, 0.5)
	blob.texture_albedo = gt
	blob.size = Vector3(0.9, 0.4, 0.9)
	add_child(blob)


func _build_character() -> void:
	var c: Dictionary = cfg.character
	var packed: PackedScene = load("res://assets/" + String(c.url).get_file())
	character = packed.instantiate()
	character.position = _v3(c.position)
	character.rotation_degrees.y = float(c.rotation_y_deg)
	character.scale = Vector3.ONE * float(c.scale)
	add_child(character)
	anim = character.find_children("*", "AnimationPlayer", true, false)[0]
	clips = anim.get_animation_list()
	for n in clips:
		anim.get_animation(n).loop_mode = Animation.LOOP_LINEAR
	skeleton = character.find_children("*", "Skeleton3D", true, false)[0]
	for i in skeleton.get_bone_count():
		if skeleton.get_bone_name(i).ends_with("Hips"):
			hips_idx = i
	_set_clip(clips[0])


func _build_camera() -> void:
	cam = Camera3D.new()
	cam.set_script(OrbitCamera)
	cam.fov = float(cfg.camera.fov)
	add_child(cam)
	_reset_camera()


func _reset_camera() -> void:
	var target := _v3(cfg.character.position) + _v3(cfg.camera.target_offset)
	cam.call("setup", _v3(cfg.camera.position), target)


# ------------------------------------------------------------------ UI
func _build_ui() -> void:
	var layer := CanvasLayer.new()
	add_child(layer)
	var panel := PanelContainer.new()
	panel.anchor_left = 0.5; panel.anchor_right = 0.5
	panel.anchor_top = 1.0; panel.anchor_bottom = 1.0
	panel.offset_left = -360; panel.offset_right = 360
	panel.offset_top = -72; panel.offset_bottom = -16
	layer.add_child(panel)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 10)
	panel.add_child(row)

	play_btn = Button.new()
	play_btn.text = "▶ Play"
	play_btn.custom_minimum_size = Vector2(110, 40)
	play_btn.pressed.connect(func(): _set_playing(not playing))
	row.add_child(play_btn)

	scrub = HSlider.new()
	scrub.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scrub.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	scrub.max_value = 1000
	scrub.drag_started.connect(func(): scrubbing = true)
	scrub.drag_ended.connect(func(_c): scrubbing = false)
	scrub.value_changed.connect(_on_scrub)
	row.add_child(scrub)

	time_lbl = Label.new()
	time_lbl.custom_minimum_size = Vector2(70, 0)
	row.add_child(time_lbl)

	clip_opt = OptionButton.new()
	for n in clips:
		clip_opt.add_item(n.replace("_", " "))
	clip_opt.disabled = clips.size() < 2
	clip_opt.item_selected.connect(func(i): _set_clip(clips[i]))
	row.add_child(clip_opt)

	var reset := Button.new()
	reset.text = "⟲ View"
	reset.pressed.connect(_reset_camera)
	row.add_child(reset)

	var credits := Label.new()
	var lines := PackedStringArray()
	for k in cfg.credits:
		lines.append("• " + String(cfg.credits[k]))
	credits.text = "\n".join(lines) + "\nDrag: orbit · Right/Middle-drag: pan · Wheel: zoom · Space: play/pause"
	credits.add_theme_font_size_override("font_size", 12)
	credits.modulate = Color(1, 1, 1, 0.85)
	credits.position = Vector2(14, 10)
	layer.add_child(credits)


func _unhandled_input(e: InputEvent) -> void:
	if e is InputEventKey and e.pressed and not e.echo and e.keycode == KEY_SPACE:
		_set_playing(not playing)


func _set_clip(n: String) -> void:
	current = n
	anim.play(n)
	anim.seek(0.0, true)
	if not playing:
		anim.pause()


func _set_playing(p: bool) -> void:
	playing = p
	if p:
		anim.play(current)
	else:
		anim.pause()
	play_btn.text = "❚❚ Pause" if p else "▶ Play"


func _on_scrub(v: float) -> void:
	if not scrubbing:
		return
	var len := anim.get_animation(current).length
	anim.seek(v / 1000.0 * len, true)


func _process(_dt: float) -> void:
	if anim == null:
		return
	var len := anim.get_animation(current).length
	var t := fmod(anim.current_animation_position, len)
	if not scrubbing:
		scrub.set_value_no_signal(t / len * 1000.0)
	time_lbl.text = "%.2f s" % t
	if hips_idx >= 0:
		var p := skeleton.global_transform * skeleton.get_bone_global_pose(hips_idx).origin
		blob.global_position = Vector3(p.x, 0.1, p.z)


func _v3(a) -> Vector3:
	return Vector3(float(a[0]), float(a[1]), float(a[2]))
