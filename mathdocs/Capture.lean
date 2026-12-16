open Lean Elab Command Informal in
run_cmd liftTermElabM do
  let snap ← match ← Realizations.Capture.capture with
    | .ok s => pure s
    | .error issues => throwError "Blueprint capture failed {repr issues}"
  let reg := snap.registry
  let nodes := reg.nodes.map fun n => Json.mkObj [
    ("id", toJson n.label.toString), ("tags", toJson n.tags),
    ("kind", toJson n.kind), ("assessment", toJson (snap.assessmentFor n.label))]
  let statements := reg.realizations.filterMap fun r => do
    guard (r.key.role == `statement)
    return Json.mkObj [
      ("id", toJson r.key),
      ("decls", toJson (r.declarations.map (·.object.native))),
      ("texts", toJson (r.documents.filterMap fun doc => (reg.document? doc).map (·.text)))]
  let uses := snap.uses.map fun e => Json.mkObj [
    ("from", toJson e.use.source.node.toString), ("to", toJson e.use.target.node.toString),
    ("origin", toJson e.use.origin), ("issue", toJson e.diagnostic)]
  -- Collect references after every node is known, independently of chapter order.
  let env ← getEnv
  let selected := snap.nativeChecks.map (·.declaration.native.toName)
  let sources ← selected.mapM fun name => do
    let some ci := env.find? name | throwError "Missing declaration {name}"
    let some mod := env.getModuleIdxFor? name | throwError "Expected an imported declaration {name}"
    let deps := ci.getUsedConstantsAsSet
    return Json.mkObj [("name", toJson name.toString),
      ("module", toJson env.header.moduleNames[mod]!),
      ("direct", toJson (selected.filter deps.contains))]
  let report := Json.mkObj [
    ("sources", toJson sources), ("nodes", toJson nodes), ("statements", toJson statements),
    ("uses", toJson uses), ("diagnostics", toJson snap.diagnostics)]
  let some path ← IO.getEnv "MATH_REPORT" | throwError "Missing report path"
  IO.FS.writeFile path report.compress
