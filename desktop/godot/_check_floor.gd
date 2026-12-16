extends SceneTree
## Check: builds main.tscn headless and prints the world height of the splat floor under the
## dancer (should be ~0, same as the web viewer).
##   godot --headless --path desktop/godot --script res://_check_floor.gd
func _init():
	var main = load("res://main.tscn").instantiate()
	root.add_child(main)
	await process_frame
	var n = main.get_node("Courtyard")
	var g = n.gaussian
	# a GDGS point near the floor under the character -> world y should be ~0
	var best := 1e9; var cnt := 0; var ys := []
	for i in range(0, g.xyz.size(), 7):
		var w: Vector3 = n.global_transform * g.xyz[i]
		if abs(w.x - 3.0) < 1.5 and abs(w.z + 2.0) < 1.5 and abs(w.y) < 0.6:
			ys.append(w.y)
	ys.sort()
	print("FLOOR n=%d median y=%.3f" % [ys.size(), ys[ys.size() / 2]])
	quit()
