class_name KitBox
extends StyleBox
## Nine-slice style box for the drawn UI kit (assets/ui/kit, buttons in assets/ui).
## Unlike StyleBoxTexture, the corner size on screen (dst, in UI units) is independent of the corner
## size in the picture (src, in texture pixels), so big hand-painted art stays sharp at any UI scale.
## src_b/dst_b: a taller bottom edge (the point of the level shield). keep_mid: the middle column keeps
## its proportions (the point stays a point) and thin strips beside it stretch instead.

var tex: Texture2D
var src := 0.0
var dst := 0.0
var src_b := -1.0
var dst_b := -1.0
var keep_mid := false
var tint := Color.WHITE


static func make(path: String, src_px: float, dst_ui: float, content := 0.0, color := Color.WHITE) -> KitBox:
	var sb := KitBox.new()
	sb.tex = Assets.tex(path)
	sb.src = src_px
	sb.dst = dst_ui
	sb.tint = color
	sb.set_content_margin_all(content)
	return sb


func _draw(ci: RID, rect: Rect2) -> void:
	if tex == null:
		return
	var ts := tex.get_size()
	var s := minf(src, minf(ts.x, ts.y) / 2.0)
	var d := minf(dst, minf(rect.size.x, rect.size.y) / 2.0)
	var sb := s if src_b < 0.0 else src_b
	var db := d if dst_b < 0.0 else minf(dst_b, rect.size.y - d)
	# columns and rows as [src from, src to, dst size]
	var cols := [[0.0, s, d], [s, ts.x - s, rect.size.x - 2.0 * d], [ts.x - s, ts.x, d]]
	if keep_mid:
		var mid := (ts.x - 2.0 * s) * d / s
		var fill := (rect.size.x - 2.0 * d - mid) / 2.0
		if fill > 0.0:
			cols = [[0.0, s, d], [s, s + 2.0, fill], [s, ts.x - s, mid], [ts.x - s - 2.0, ts.x - s, fill], [ts.x - s, ts.x, d]]
	var rows := [[0.0, s, d], [s, ts.y - sb, rect.size.y - d - db], [ts.y - sb, ts.y, db]]
	var rid := tex.get_rid()
	var y := rect.position.y
	for r in rows:
		var x := rect.position.x
		for c in cols:
			if c[2] > 0.0 and r[2] > 0.0:
				RenderingServer.canvas_item_add_texture_rect_region(ci, Rect2(x, y, c[2], r[2]), rid,
					Rect2(c[0], r[0], c[1] - c[0], r[1] - r[0]), tint)
			x += c[2]
		y += r[2]
