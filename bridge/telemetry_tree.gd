extends SceneTree
## Single-player full-lifecycle telemetry & autopilot bridge for Buckshot Roulette (Godot 4.1.1).
##
## Launched against the unmodified Steam executable:
##   "Buckshot Roulette.exe" --script "<path>/bridge/telemetry_tree.gd"
##
## Architecture:
## - Outbound UDP 127.0.0.1:19876 -> live JSON state & phase snapshots (every 100ms).
## - Inbound  UDP 127.0.0.1:19877 -> single-player autopilot actions from Python HUD.
## - Strictly single-player: automatically pauses on any multiplayer (`MP_*`) scene.
## - Supports seamless handoff at ANY moment from splash/menu -> bathroom -> waiver ->
##   item grab & placement -> combat -> briefcase/ending/retry!


class SinglePlayerBridgeNode extends Node:
	const HOST := "127.0.0.1"
	const TELEMETRY_PORT := 19876
	const COMMAND_PORT := 19877
	const POLL_INTERVAL := 0.10

	var _udp_out := PacketPeerUDP.new()
	var _udp_in := PacketPeerUDP.new()
	var _accum := 0.0
	var _heartbeat_accum := 0.0
	var _cooldown := 0.0
	var _last_payload := ""
	var _last_exec_code := ""
	var _last_exec_arg := ""
	var _last_cmd_seq := -1

	# Deferred two-step actions
	var _pending_shot := ""
	var _pending_shot_timer := 0.0
	var _pending_steal := ""
	var _docked_mode := false

	# Cached scene references
	var _cached_scene : Node = null
	var _cached_menu : Node = null
	var _cached_rm : Node = null
	var _cached_intro : Node = null
	var _cached_sign : Node = null
	var _cached_shotgun : Node = null
	var _cached_inter : Node = null
	var _cached_burner : Node = null
	var _cached_dialogue : Node = null
	var _cached_brief : Node = null
	var _cached_ending : Node = null
	var _cached_heaven : Node = null

	func _ready() -> void:
		name = "SinglePlayerBridge"
		process_mode = Node.PROCESS_MODE_ALWAYS
		_udp_out.set_dest_address(HOST, TELEMETRY_PORT)
		_udp_in.bind(COMMAND_PORT, HOST)
		_send_json({"status": "booted", "phase": "booted", "version": "2.2"})

	func _exit_tree() -> void:
		_udp_in.close()
		_udp_out.close()

	func _process(delta: float) -> void:
		if _cooldown > 0.0:
			_cooldown = maxf(0.0, _cooldown - delta)

		if _docked_mode and DisplayServer.window_get_mode() != DisplayServer.WINDOW_MODE_WINDOWED:
			DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_WINDOWED)

		_process_pending_shot(delta)
		_poll_incoming_commands()

		_accum += delta
		_heartbeat_accum += delta
		if _accum < POLL_INTERVAL:
			return
		_accum = 0.0
		_poll_and_send()

	func _send_json(dict: Dictionary) -> void:
		var text := JSON.stringify(dict)
		if text != _last_payload or _heartbeat_accum >= 1.0:
			_last_payload = text
			_heartbeat_accum = 0.0
			_udp_out.put_packet(text.to_utf8_buffer())

	func _is_multiplayer_scene(scene: Node) -> bool:
		if scene == null:
			return false
		var fpath := str(scene.scene_file_path).to_lower()
		if "multiplayer" in fpath or "/mp_" in fpath:
			return true
		return str(scene.name).to_lower().begins_with("mp_")

	func _find_by_suffix(root_node: Node, suffix: String) -> Node:
		if root_node == null:
			return null
		var scr = root_node.get_script()
		if scr != null and str(scr.resource_path).ends_with(suffix):
			return root_node
		for child in root_node.get_children():
			var found := _find_by_suffix(child, suffix)
			if found != null:
				return found
		return null

	func _refresh_scene_refs(scene: Node) -> void:
		if scene == _cached_scene:
			return
		_cached_scene = scene
		_cached_menu = _find_by_suffix(scene, "/scripts/MenuManager.gd")
		_cached_rm = _find_by_suffix(scene, "/scripts/RoundManager.gd")
		_cached_intro = _find_by_suffix(scene, "/scripts/IntroManager.gd")
		_cached_sign = _find_by_suffix(scene, "/scripts/SignatureManager.gd")
		_cached_shotgun = _find_by_suffix(scene, "/scripts/ShotgunShooting.gd")
		_cached_inter = _find_by_suffix(scene, "/scripts/InteractionManager.gd")
		_cached_burner = _find_by_suffix(scene, "/scripts/BurnerPhone.gd")
		_cached_brief = _find_by_suffix(scene, "/scripts/BriefcaseMachine.gd")
		_cached_ending = _find_by_suffix(scene, "/scripts/EndingManager.gd")
		_cached_heaven = _find_by_suffix(scene, "/scripts/HeavenManager.gd")
		if is_instance_valid(_cached_burner):
			_cached_dialogue = _cached_burner.get("dia")
		else:
			_cached_dialogue = _find_by_suffix(scene, "/scripts/DialogueManager.gd")
		_pending_shot = ""
		_pending_steal = ""

	# ---------- Exact Phase Detection Across Entire Single-Player Lifecycle ----------

	func _branch_allowed(obj: Node, prop: String) -> bool:
		if not is_instance_valid(obj):
			return false
		var br = obj.get(prop)
		return is_instance_valid(br) and bool(br.get("interactionAllowed"))

	func _ctrl_visible(obj: Node, prop: String) -> bool:
		if not is_instance_valid(obj):
			return false
		var ctrl = obj.get(prop)
		return is_instance_valid(ctrl) and (ctrl is CanvasItem) and ctrl.visible

	func _can_shoot_in_combat(rm: Node) -> bool:
		if _ctrl_visible(rm, "deskUI_shotgun"):
			return true
		var perm = rm.get("perm")
		if is_instance_valid(perm):
			var branches = perm.get("interactionBranchArray")
			if branches is Array:
				for b in branches:
					if is_instance_valid(b) and str(b.get("interactionAlias")) == "shotgun":
						return bool(b.get("interactionAllowed"))
		return false

	func _find_free_allowed_grid(item_mgr: Node) -> int:
		# NOTE: Do NOT check `item_mgr.moving` here! In Buckshot Roulette's ItemManager.gd,
		# `GrabItem()` leaves `moving = true` until `PlaceDownItem()` is called.
		# Instead, `GridParents(true)` sets `interactionAllowed = true` on empty grids
		# ONLY after the grab lerp finishes!
		if not is_instance_valid(item_mgr):
			return -1
		var grids = item_mgr.get("gridParentArray")
		var occ = item_mgr.get("gridOccupiedArray")
		if not (grids is Array) or not (occ is Array):
			return -1
		var n := mini(grids.size(), occ.size())
		for i in range(n):
			if bool(occ[i]):
				continue
			var gp = grids[i]
			if is_instance_valid(gp) and gp.get_child_count() >= 1:
				var br = gp.get_child(0)
				if is_instance_valid(br) and bool(br.get("interactionAllowed")):
					return i
		return -1

	func _detect_menu_phase() -> String:
		if not is_instance_valid(_cached_menu):
			return "menu"
		if bool(_cached_menu.get("viewing_intro")):
			return "menu_intro"
		if str(_cached_menu.get("currentScreen")) == "main":
			var mb = _cached_menu.get("mouseblocker")
			if not (is_instance_valid(mb) and mb is CanvasItem and mb.visible):
				return "menu_ready"
		return "menu"

	func _detect_main_phase(rm: Node, item_mgr: Node, dealer_ai: Node) -> String:
		# 1. Ending screen waiting for any key
		if is_instance_valid(_cached_ending) and bool(_cached_ending.get("waitingForInput")):
			return "ending_wait"

		# 2. Death / Heaven door / Retry
		if is_instance_valid(_cached_heaven):
			if _branch_allowed(_cached_heaven, "intbranch_heavendoor"):
				return "heaven_door"
			if _ctrl_visible(_cached_heaven, "btn_retry"):
				return "heaven_retry"

		# 3. Victory briefcase latches & lid
		if is_instance_valid(_cached_brief):
			if _branch_allowed(_cached_brief, "intbranch_L"):
				return "briefcase_latch_l"
			if _branch_allowed(_cached_brief, "intbranch_R"):
				return "briefcase_latch_r"
			if _branch_allowed(_cached_brief, "intbranch_lid"):
				return "briefcase_lid"

		# 4. Double or Nothing continuation prompt
		if _ctrl_visible(rm, "btnParent_doubleor") or _branch_allowed(rm, "intbranch_yes"):
			return "double_choice"

		# 5. Intro / Bathroom / Pills / Backroom door
		if is_instance_valid(_cached_intro):
			if _branch_allowed(_cached_intro, "intbranch_pillyes") or _ctrl_visible(_cached_intro, "btn_pillsYes"):
				return "pill_choice"
			if _branch_allowed(_cached_intro, "intbranch_bathroomdoor"):
				if _branch_allowed(_cached_intro, "intbranch_pillbottle"):
					return "bathroom_choice"
				return "bathroom_door"
			if _branch_allowed(_cached_intro, "intbranch_backroomdoor"):
				return "backroom_door"

		# 6. Waiver pickup & signature machine
		if is_instance_valid(_cached_sign):
			if _branch_allowed(_cached_sign, "intrbranch_waiver") or _ctrl_visible(_cached_sign, "btn_waiver"):
				return "waiver_pickup"
			if _ctrl_visible(_cached_sign, "btnParent_signature"):
				return "waiver_sign"
			var s_branches = _cached_sign.get("intbranches")
			if s_branches is Array and s_branches.size() > 0 and is_instance_valid(s_branches[0]) and bool(s_branches[0].get("interactionAllowed")):
				return "waiver_sign"

		# 7. Combat target selection (after GrabShotgun)
		if is_instance_valid(_cached_shotgun) and _ctrl_visible(_cached_shotgun, "btnParent_shootingChoice"):
			return "shoot_target"

		# 8. Adrenaline steal selection
		if is_instance_valid(item_mgr):
			var interaction = item_mgr.get("interaction")
			if is_instance_valid(interaction) and bool(interaction.get("stealing")) and bool(interaction.get("stealing_fs")):
				if _ctrl_visible(item_mgr, "btnParent_stealing"):
					return "stealing"

			# 9. Item distribution: place grabbed item onto empty grid (check BEFORE grab_item!)
			if _find_free_allowed_grid(item_mgr) >= 0:
				return "place_grid"

			# 10. Item distribution: grab next item from briefcase
			if _branch_allowed(item_mgr, "interaction_intake"):
				return "grab_item"

		# 11. Normal combat turn
		if _can_shoot_in_combat(rm):
			if is_instance_valid(dealer_ai) and bool(dealer_ai.get("dealerHoldingShotgun")):
				return "busy"
			return "combat"

		return "busy"

	# ---------- Native Single-Player Autopilot Executor ----------

	func _process_pending_shot(delta: float) -> void:
		if _pending_shot == "":
			return
		_pending_shot_timer -= delta
		if _pending_shot_timer > 0.0:
			return
		if not is_instance_valid(_cached_shotgun):
			_pending_shot = ""
			return
		if _ctrl_visible(_cached_shotgun, "btnParent_shootingChoice"):
			var target := _pending_shot
			_pending_shot = ""
			var dec = _cached_shotgun.get("decisionText")
			if is_instance_valid(_cached_inter):
				_cached_inter.set("fs_dec", true)
			if is_instance_valid(dec):
				dec.call("SetUI", false)
			_cached_shotgun.call("Shoot", target)
			_cooldown = 1.0
			_last_exec_code = "shoot_dealer" if target == "dealer" else "shoot_self"
			_last_exec_arg = ""
		elif _pending_shot_timer < -3.0:
			_pending_shot = ""

	func _find_table_item_node(item_mgr: Node, target_name: String, player_side: bool) -> Node:
		if not is_instance_valid(item_mgr):
			return null
		var spawn_parent = item_mgr.get("itemSpawnParent")
		if not is_instance_valid(spawn_parent):
			return null
		var want := target_name.strip_edges().to_lower()
		for child in spawn_parent.get_children():
			if not is_instance_valid(child) or child.is_queued_for_deletion() or child.get_child_count() < 2:
				continue
			var br = child.get_child(1)
			if not is_instance_valid(br):
				continue
			var iname = br.get("itemName")
			var is_p = br.get("isPlayerSide")
			if iname == null or is_p == null:
				continue
			if bool(is_p) != player_side:
				continue
			if str(iname).strip_edges().to_lower() != want:
				continue
			if bool(br.get("interactionInvalid")):
				continue
			if not bool(br.get("interactionAllowed")):
				continue
			return child
		return null

	func _poll_incoming_commands() -> void:
		while _udp_in.get_available_packet_count() > 0:
			var raw := _udp_in.get_packet().get_string_from_utf8()
			var parsed = JSON.parse_string(raw)
			if parsed is Dictionary:
				_handle_command(parsed)

	func _handle_command(cmd_dict: Dictionary) -> void:
		var tree := get_tree()
		if tree == null or not is_instance_valid(tree.current_scene):
			return
		var scene := tree.current_scene
		if _is_multiplayer_scene(scene):
			return
		_refresh_scene_refs(scene)

		var cmd := str(cmd_dict.get("cmd", ""))

		# Native window preparation for Unified View docking (always runs, ignores combat cooldown)
		if cmd == "prepare_dock":
			_docked_mode = true
			DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_WINDOWED)
			DisplayServer.window_set_flag(DisplayServer.WINDOW_FLAG_RESIZE_DISABLED, false)
			DisplayServer.window_set_flag(DisplayServer.WINDOW_FLAG_BORDERLESS, true)
			var win := tree.root
			if is_instance_valid(win):
				win.content_scale_aspect = Window.CONTENT_SCALE_ASPECT_KEEP
			return
		if cmd == "end_dock":
			_docked_mode = false
			DisplayServer.window_set_flag(DisplayServer.WINDOW_FLAG_BORDERLESS, false)
			return
		if cmd == "quit_game":
			tree.quit(0)
			return

		var seq_id := int(cmd_dict.get("seq", -1))
		if seq_id >= 0 and seq_id == _last_cmd_seq:
			return
		if _cooldown > 0.0 or _pending_shot != "":
			return

		# Menu-scene commands
		if is_instance_valid(_cached_menu):
			var mphase := _detect_menu_phase()
			if cmd == "menu_skip" and mphase == "menu_intro":
				_last_cmd_seq = seq_id
				_cooldown = 0.8
				_cached_menu.call("SkipIntro")
				_last_exec_code = "menu_skip"
				_last_exec_arg = ""
			elif cmd == "menu_start" and mphase == "menu_ready":
				_last_cmd_seq = seq_id
				_cooldown = 1.5
				_cached_menu.call("Start")
				_last_exec_code = "menu_start"
				_last_exec_arg = ""
			return

		# Death/Heaven scene (may not have RoundManager)
		if not is_instance_valid(_cached_rm):
			if is_instance_valid(_cached_heaven):
				if cmd == "heaven_door" and _branch_allowed(_cached_heaven, "intbranch_heavendoor"):
					_last_cmd_seq = seq_id
					_cooldown = 1.5
					_cached_heaven.call("Fly")
					_last_exec_code = "heaven_door"
					_last_exec_arg = ""
				elif cmd == "heaven_retry" and _ctrl_visible(_cached_heaven, "btn_retry"):
					_last_cmd_seq = seq_id
					_cooldown = 1.5
					_cached_heaven.call("Button_Retry")
					_last_exec_code = "heaven_retry"
					_last_exec_arg = ""
			return

		var rm := _cached_rm
		var item_mgr = rm.get("itemManager")
		var dealer_ai = rm.get("dealerAI")
		var phase := _detect_main_phase(rm, item_mgr, dealer_ai)

		match cmd:
			# --- Intro / Bathroom / Waiver ---
			"take_pills":
				if phase == "bathroom_choice" and is_instance_valid(_cached_intro):
					_last_cmd_seq = seq_id
					_cooldown = 1.2
					_cached_intro.call("Interaction_PillBottle")
					_last_exec_code = "take_pills"
					_last_exec_arg = ""
			"pill_yes":
				if phase == "pill_choice" and is_instance_valid(_cached_intro):
					_last_cmd_seq = seq_id
					_cooldown = 1.2
					_cached_intro.call("SelectedPill", true)
					_last_exec_code = "pill_yes"
					_last_exec_arg = ""
			"pill_no":
				if phase == "pill_choice" and is_instance_valid(_cached_intro):
					_last_cmd_seq = seq_id
					_cooldown = 1.2
					_cached_intro.call("SelectedPill", false)
					_last_exec_code = "pill_no"
					_last_exec_arg = ""
			"bathroom_door":
				if (phase == "bathroom_door" or phase == "bathroom_choice") and is_instance_valid(_cached_intro):
					_last_cmd_seq = seq_id
					_cooldown = 1.5
					_cached_intro.call("Interaction_BathroomDoor")
					_last_exec_code = "bathroom_door"
					_last_exec_arg = ""
			"backroom_door":
				if phase == "backroom_door" and is_instance_valid(_cached_intro):
					_last_cmd_seq = seq_id
					_cooldown = 1.5
					_cached_intro.call("Interaction_BackroomDoor")
					_last_exec_code = "backroom_door"
					_last_exec_arg = ""
			"waiver_pickup":
				if phase == "waiver_pickup" and is_instance_valid(_cached_sign):
					_last_cmd_seq = seq_id
					_cooldown = 1.2
					_cached_sign.call("PickUpWaiver")
					_last_exec_code = "waiver_pickup"
					_last_exec_arg = ""
			"waiver_sign":
				if phase == "waiver_sign" and is_instance_valid(_cached_sign):
					_last_cmd_seq = seq_id
					var idx_m := int(_cached_sign.get("markerIndex")) if _cached_sign.get("markerIndex") != null else 0
					if idx_m == 0:
						_cooldown = 0.28
						_cached_sign.call("GetInput", "A", "")
						_last_exec_code = "waiver_type"
						_last_exec_arg = "A"
					elif idx_m == 1:
						_cooldown = 0.28
						_cached_sign.call("GetInput", "I", "")
						_last_exec_code = "waiver_type"
						_last_exec_arg = "I"
					else:
						_cooldown = 1.5
						_cached_sign.call("GetInput", "", "enter")
						_last_exec_code = "waiver_enter"
						_last_exec_arg = ""

			# --- Item Grab & Grid Placement ---
			"grab_item":
				if phase == "grab_item" and is_instance_valid(item_mgr):
					_last_cmd_seq = seq_id
					_cooldown = 0.55
					item_mgr.call("GrabItem")
					_last_exec_code = "grab_item"
					_last_exec_arg = ""
			"place_grid":
				if phase == "place_grid" and is_instance_valid(item_mgr):
					var slot := _find_free_allowed_grid(item_mgr)
					if slot >= 0:
						_last_cmd_seq = seq_id
						_cooldown = 0.55
						item_mgr.call("PlaceDownItem", slot)
						_last_exec_code = "place_grid"
						_last_exec_arg = str(slot + 1)

			# --- Combat Actions ---
			"shoot_opponent":
				if phase == "combat" and is_instance_valid(_cached_shotgun):
					_last_cmd_seq = seq_id
					_cooldown = 0.8
					_pending_shot = "dealer"
					_pending_shot_timer = 0.55
					_cached_shotgun.call("GrabShotgun")
					_last_exec_code = "aim_dealer"
					_last_exec_arg = ""
			"shoot_self":
				if phase == "combat" and is_instance_valid(_cached_shotgun):
					_last_cmd_seq = seq_id
					_cooldown = 0.8
					_pending_shot = "self"
					_pending_shot_timer = 0.55
					_cached_shotgun.call("GrabShotgun")
					_last_exec_code = "aim_self"
					_last_exec_arg = ""
			"use_item":
				if phase == "combat" and is_instance_valid(item_mgr):
					var item_name := str(cmd_dict.get("item", ""))
					var item_node := _find_table_item_node(item_mgr, item_name, true)
					var interaction = item_mgr.get("interaction")
					if is_instance_valid(item_node) and is_instance_valid(interaction):
						_last_cmd_seq = seq_id
						_cooldown = 1.1
						var orig_name := str(item_node.get_child(1).get("itemName"))
						interaction.call("PickupItemFromTable", item_node, orig_name)
						_last_exec_code = "use_item"
						_last_exec_arg = orig_name.to_lower()
			"adrenaline":
				if phase == "combat" and is_instance_valid(item_mgr):
					var adr_node := _find_table_item_node(item_mgr, "adrenaline", true)
					var interaction = item_mgr.get("interaction")
					if is_instance_valid(adr_node) and is_instance_valid(interaction):
						_last_cmd_seq = seq_id
						_cooldown = 1.5
						_pending_steal = str(cmd_dict.get("target", "")).strip_edges().to_lower()
						var orig_name := str(adr_node.get_child(1).get("itemName"))
						interaction.call("PickupItemFromTable", adr_node, orig_name)
						_last_exec_code = "adrenaline"
						_last_exec_arg = _pending_steal
			"steal_item":
				if phase == "stealing" and is_instance_valid(item_mgr):
					var want := str(cmd_dict.get("target", _pending_steal)).strip_edges().to_lower()
					var target_node := _find_table_item_node(item_mgr, want, false)
					var interaction = item_mgr.get("interaction")
					if is_instance_valid(target_node) and is_instance_valid(interaction):
						_last_cmd_seq = seq_id
						_cooldown = 1.2
						_pending_steal = ""
						var orig_name := str(target_node.get_child(1).get("itemName"))
						interaction.call("PickupItemFromTable", target_node, orig_name)
						_last_exec_code = "steal_item"
						_last_exec_arg = orig_name.to_lower()

			# --- Post-Round / Victory / Death ---
			"double_yes":
				if phase == "double_choice":
					_last_cmd_seq = seq_id
					_cooldown = 1.2
					rm.call("Response", true)
					_last_exec_code = "double_yes"
					_last_exec_arg = ""
			"double_no":
				if phase == "double_choice":
					_last_cmd_seq = seq_id
					_cooldown = 1.2
					rm.call("Response", false)
					_last_exec_code = "double_no"
					_last_exec_arg = ""
			"briefcase_latch_l":
				if phase == "briefcase_latch_l" and is_instance_valid(_cached_brief):
					_last_cmd_seq = seq_id
					_cooldown = 0.7
					_cached_brief.call("OpenLatch", "L")
					_last_exec_code = "latch_l"
					_last_exec_arg = ""
			"briefcase_latch_r":
				if phase == "briefcase_latch_r" and is_instance_valid(_cached_brief):
					_last_cmd_seq = seq_id
					_cooldown = 0.7
					_cached_brief.call("OpenLatch", "R")
					_last_exec_code = "latch_r"
					_last_exec_arg = ""
			"briefcase_lid":
				if phase == "briefcase_lid" and is_instance_valid(_cached_brief):
					_last_cmd_seq = seq_id
					_cooldown = 1.5
					_cached_brief.call("OpenLid")
					_last_exec_code = "briefcase_lid"
					_last_exec_arg = ""
			"ending_exit":
				if phase == "ending_wait" and is_instance_valid(_cached_ending):
					_last_cmd_seq = seq_id
					_cooldown = 2.0
					_cached_ending.set("waitingForInput", false)
					_cached_ending.call("ExitGame")
					_last_exec_code = "ending_exit"
					_last_exec_arg = ""
			"heaven_door":
				if phase == "heaven_door" and is_instance_valid(_cached_heaven):
					_last_cmd_seq = seq_id
					_cooldown = 1.5
					_cached_heaven.call("Fly")
					_last_exec_code = "heaven_door"
					_last_exec_arg = ""
			"heaven_retry":
				if phase == "heaven_retry" and is_instance_valid(_cached_heaven):
					_last_cmd_seq = seq_id
					_cooldown = 1.5
					_cached_heaven.call("Button_Retry")
					_last_exec_code = "heaven_retry"
					_last_exec_arg = ""

	# ---------- Telemetry Snapshot ----------

	func _scan_table_items(item_mgr: Node) -> Dictionary:
		var p_items : Array = []
		var d_items : Array = []
		if not is_instance_valid(item_mgr):
			return {"player": p_items, "dealer": d_items}
		var spawn_parent = item_mgr.get("itemSpawnParent")
		if not is_instance_valid(spawn_parent):
			return {"player": p_items, "dealer": d_items}
		for child in spawn_parent.get_children():
			if not is_instance_valid(child) or child.is_queued_for_deletion() or child.get_child_count() < 2:
				continue
			var branch = child.get_child(1)
			if not is_instance_valid(branch):
				continue
			var iname = branch.get("itemName")
			var is_p = branch.get("isPlayerSide")
			if iname != null and typeof(iname) == TYPE_STRING and is_p != null:
				var sname := str(iname).strip_edges().to_lower()
				if sname != "":
					if bool(is_p):
						p_items.append(sname)
					else:
						d_items.append(sname)
		return {"player": p_items, "dealer": d_items}

	func _detect_is_player_turn(dealer_ai: Node, phase: String) -> bool:
		if phase in ["combat", "shoot_target", "stealing", "grab_item", "place_grid", "double_choice"]:
			return true
		if is_instance_valid(dealer_ai):
			if bool(dealer_ai.get("dealerHoldingShotgun")):
				return false
			var mlf = dealer_ai.get("mainLoopFinished")
			if mlf != null and not bool(mlf):
				return false
		return true

	func _poll_and_send() -> void:
		var tree := get_tree()
		if tree == null:
			return
		var scene := tree.current_scene
		if not is_instance_valid(scene):
			_send_json({"status": "menu", "phase": "menu", "last_exec_code": _last_exec_code, "last_exec_arg": _last_exec_arg})
			return

		if _is_multiplayer_scene(scene):
			_cached_scene = scene
			_cached_rm = null
			_pending_shot = ""
			_pending_steal = ""
			_send_json({"status": "multiplayer_paused", "phase": "multiplayer_paused"})
			return

		_refresh_scene_refs(scene)

		if is_instance_valid(_cached_menu):
			_send_json({
				"status": "menu",
				"phase": _detect_menu_phase(),
				"last_exec_code": _last_exec_code,
				"last_exec_arg": _last_exec_arg,
			})
			return

		if not is_instance_valid(_cached_rm):
			var non_rm_phase := "busy"
			if is_instance_valid(_cached_heaven):
				if _branch_allowed(_cached_heaven, "intbranch_heavendoor"):
					non_rm_phase = "heaven_door"
				elif _ctrl_visible(_cached_heaven, "btn_retry"):
					non_rm_phase = "heaven_retry"
			_send_json({
				"status": "menu",
				"phase": non_rm_phase,
				"last_exec_code": _last_exec_code,
				"last_exec_arg": _last_exec_arg,
			})
			return

		var rm := _cached_rm
		var spawner = rm.get("shellSpawner")
		var item_mgr = rm.get("itemManager")
		var dealer_ai = rm.get("dealerAI")
		var pdata = rm.get("playerData")

		var phase := _detect_main_phase(rm, item_mgr, dealer_ai)

		var seq : Array = []
		var live_cnt := 0
		var blank_cnt := 0
		if is_instance_valid(spawner):
			var raw_seq = spawner.get("sequenceArray")
			if raw_seq is Array:
				for s in raw_seq:
					var sval := str(s).to_lower()
					if sval == "live" or sval == "blank":
						seq.append(sval)
						if sval == "live":
							live_cnt += 1
						else:
							blank_cnt += 1

		var max_hp := 4
		var items_per_load := 4
		var cur_round := int(rm.get("currentRound")) if rm.get("currentRound") != null else 0
		var r_arr = rm.get("roundArray")
		if r_arr is Array and r_arr.size() > 0:
			var r0 = r_arr[0]
			if is_instance_valid(r0) and r0.get("startingHealth") != null and int(r0.get("startingHealth")) > 0:
				max_hp = int(r0.get("startingHealth"))
			if cur_round >= 0 and cur_round < r_arr.size():
				var rc = r_arr[cur_round]
				if is_instance_valid(rc):
					if rc.get("startingHealth") != null and int(rc.get("startingHealth")) > 0:
						max_hp = int(rc.get("startingHealth"))
					var using_items := bool(rc.get("usingItems")) if rc.get("usingItems") != null else false
					items_per_load = int(rc.get("numberOfItemsToGrab")) if using_items and rc.get("numberOfItemsToGrab") != null else 0

		var endless := bool(rm.get("endless")) if rm.get("endless") != null else false
		var batch_index := int(pdata.get("currentBatchIndex")) if (is_instance_valid(pdata) and pdata.get("currentBatchIndex") != null) else 0
		var p_hp := int(rm.get("health_player")) if rm.get("health_player") != null else 0
		var d_hp := int(rm.get("health_opponent")) if rm.get("health_opponent") != null else 0
		max_hp = maxi(max_hp, maxi(p_hp, d_hp))

		var d_cuffed := bool(rm.get("dealerCuffed")) if rm.get("dealerCuffed") != null else false
		var d_break := bool(dealer_ai.get("dealerAboutToBreakFree")) if (is_instance_valid(dealer_ai) and dealer_ai.get("dealerAboutToBreakFree") != null) else false
		var dealer_cuff_state := (1 if d_break else 2) if d_cuffed else 0

		var p_cuffed := bool(rm.get("playerCuffed")) if rm.get("playerCuffed") != null else false
		var p_break := bool(rm.get("playerAboutToBreakFree")) if (is_instance_valid(rm) and rm.get("playerAboutToBreakFree") != null) else false
		var player_cuff_state := (1 if p_break else 2) if p_cuffed else 0

		var d_knows := bool(dealer_ai.get("dealerKnowsShell")) if (is_instance_valid(dealer_ai) and dealer_ai.get("dealerKnowsShell") != null) else false
		var d_known_val := str(dealer_ai.get("knownShell")).to_lower() if (is_instance_valid(dealer_ai) and dealer_ai.get("knownShell") != null) else ""

		var turn_items : Array = []
		var raw_ti = rm.get("playerCurrentTurnItemArray")
		if raw_ti is Array:
			for it in raw_ti:
				turn_items.append(str(it).to_lower())

		var dia_text := ""
		var phone_slot := -1
		if is_instance_valid(_cached_dialogue):
			var ui_lbl = _cached_dialogue.get("dialogueUI")
			if is_instance_valid(ui_lbl) and ui_lbl is Label and ui_lbl.visible:
				dia_text = str(ui_lbl.text)
				if dia_text != "":
					for idx in range(1, 7):
						var key := "SEQUENCE" + str(idx + 1)
						var translated := TranslationServer.translate(key)
						if translated != "" and translated != key and translated in dia_text:
							phone_slot = idx
							break

		var player_anim := ""
		if is_instance_valid(item_mgr):
			var interaction = item_mgr.get("interaction")
			if is_instance_valid(interaction):
				var anim_p = interaction.get("animator_playerHands")
				if is_instance_valid(anim_p) and anim_p is AnimationPlayer and anim_p.is_playing():
					player_anim = str(anim_p.current_animation)

		var items_map := _scan_table_items(item_mgr)
		var don_rounds := int(rm.get("double_or_nothing_rounds_beat")) if rm.get("double_or_nothing_rounds_beat") != null else 0
		var don_score := int(rm.get("double_or_nothing_score")) if rm.get("double_or_nothing_score") != null else 0
		var end_score := int(rm.get("endscore")) if rm.get("endscore") != null else 0
		var current_cash := maxi(don_score, end_score)
		if not endless and is_instance_valid(pdata):
			var cigs := int(pdata.get("stat_cigSmoked")) if pdata.get("stat_cigSmoked") != null else 0
			var beer_ml := int(pdata.get("stat_beerDrank")) if pdata.get("stat_beerDrank") != null else 0
			current_cash = maxi(0, 70000 - cigs * 220 - int(beer_ml * 1.5))

		_send_json({
			"status": "in_game",
			"phase": phase,
			"endless": endless,
			"batch_index": batch_index,
			"current_round": cur_round,
			"don_rounds_beat": don_rounds,
			"current_cash": current_cash,
			"player_hp": p_hp,
			"dealer_hp": d_hp,
			"max_hp": max_hp,
			"items_per_load": items_per_load,
			"player_wires_cut": bool(rm.get("wireIsCut_player")) if rm.get("wireIsCut_player") != null else false,
			"dealer_wires_cut": bool(rm.get("wireIsCut_dealer")) if rm.get("wireIsCut_dealer") != null else false,
			"saw_active": bool(rm.get("barrelSawedOff")) if rm.get("barrelSawedOff") != null else false,
			"dealer_cuff": dealer_cuff_state,
			"player_cuff": player_cuff_state,
			"is_player_turn": _detect_is_player_turn(dealer_ai, phase),
			"player_items": items_map["player"],
			"dealer_items": items_map["dealer"],
			"sequence": seq,
			"live_count": live_cnt,
			"blank_count": blank_cnt,
			"dealer_knows_shell": d_knows,
			"dealer_known_shell": d_known_val,
			"player_turn_items": turn_items,
			"player_anim": player_anim,
			"phone_slot": phone_slot,
			"pending_steal": _pending_steal,
			"last_exec_code": _last_exec_code,
			"last_exec_arg": _last_exec_arg,
		})


func _initialize() -> void:
	var bridge := SinglePlayerBridgeNode.new()
	root.add_child(bridge)

	var main_scene : String = str(ProjectSettings.get_setting("application/run/main_scene", "res://scenes/menu.tscn"))
	var err := change_scene_to_file(main_scene)
	if err != OK:
		push_error("SinglePlayerBridge failed to load main_scene: " + str(err))

	if "--telemetry-selftest" in OS.get_cmdline_user_args() or "--telemetry-selftest" in OS.get_cmdline_args():
		print("TELEMETRY_BRIDGE_SELFTEST_OK main_scene=" + main_scene + " err=" + str(err))
		quit(0)
