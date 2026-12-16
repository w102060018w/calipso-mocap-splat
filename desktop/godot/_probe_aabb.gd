extends SceneTree
## Probe: prints a few splat positions as GDGS stores them after import. GDGS recentres the
## splats on their centroid, so (raw SOG position - printed position) is the constant
## scene.json splat.gdgs_import_centre. Raw positions come from decoding the SOG in Python
## (means_l/means_u, lerp(mins, maxs), sign(v)*(exp|v|-1)).
##   godot --headless --path desktop/godot --script res://_probe_aabb.gd
func _init():
	var g = load("res://assets/scene.sog")
	for i in [0, 1000, 777777, g.xyz.size() - 1]:
		var v: Vector3 = g.xyz[i]
		print("P %d %.6f %.6f %.6f" % [i, v.x, v.y, v.z])
	quit()
