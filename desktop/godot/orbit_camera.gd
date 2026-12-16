extends Camera3D
## Minimal orbit camera: left-drag orbit, right/middle-drag pan, wheel zoom.
## The camera never goes below the floor (pitch clamped above the horizon).

var target := Vector3.ZERO
var yaw := 0.0
var pitch := 0.3
var dist := 6.0
var _orbit := false
var _pan := false


func setup(pos: Vector3, tgt: Vector3) -> void:
	target = tgt
	var d := pos - tgt
	dist = d.length()
	yaw = atan2(d.x, d.z)
	pitch = asin(clamp(d.y / dist, -1.0, 1.0))
	_apply()


func _unhandled_input(e: InputEvent) -> void:
	if e is InputEventMouseButton:
		match e.button_index:
			MOUSE_BUTTON_LEFT: _orbit = e.pressed
			MOUSE_BUTTON_RIGHT, MOUSE_BUTTON_MIDDLE: _pan = e.pressed
			MOUSE_BUTTON_WHEEL_UP: dist = max(0.8, dist * 0.9)
			MOUSE_BUTTON_WHEEL_DOWN: dist = min(25.0, dist * 1.1)
		_apply()
	elif e is InputEventMouseMotion:
		if _orbit:
			yaw -= e.relative.x * 0.006
			pitch = clamp(pitch + e.relative.y * 0.006, 0.02, 1.5)
		elif _pan:
			var right := global_transform.basis.x
			var fwd := Vector3(-sin(yaw), 0, -cos(yaw))
			target += (-right * e.relative.x + fwd * e.relative.y) * dist * 0.0015
		_apply()
	elif e is InputEventMagnifyGesture:
		dist = clamp(dist / e.factor, 0.8, 25.0)
		_apply()
	elif e is InputEventPanGesture:
		yaw -= e.delta.x * 0.03
		pitch = clamp(pitch + e.delta.y * 0.03, 0.02, 1.5)
		_apply()


func _apply() -> void:
	var off := Vector3(sin(yaw) * cos(pitch), sin(pitch), cos(yaw) * cos(pitch)) * dist
	look_at_from_position(target + off, target, Vector3.UP)
