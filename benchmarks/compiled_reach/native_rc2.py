"""Preserve the arena error-handling contract while reusing the compiled traversal."""
from benchmarks.compiled_reach.native import changed as compiled
from benchmarks.opponent_slip.native import replace


def changed(source):
    result=compiled(source)
    exact='format!("inconsistent owner/actions in information set {}", node.infoset)'
    result=replace(result,'return Err("inconsistent owner/actions in information set".into());',
                   'return Err('+exact+');')
    result=replace(result,'.ok_or_else(||"inconsistent actions in information set".to_string())?',
                   '.ok_or_else(||'+exact+')?')
    return result
