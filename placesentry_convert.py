"""Optional read-only Roblox binary scan projection using an explicitly chosen Lune."""
from contextlib import contextmanager
from pathlib import Path
import shutil
import subprocess
import tempfile

MAX_INPUT_BYTES = 64 * 1024 * 1024
# Emits only properties that the scanner uses, not Script.Source or unrelated
# assets. The parser does not execute scripts contained in the place/model.
_CONVERT = r'''
local fs = require("@lune/fs")
local process = require("@lune/process")
local roblox = require("@lune/roblox")
local input, output, kind = process.args[1], process.args[2], process.args[3]
assert(input and output and kind, "Expected source, destination, and format")
local content = fs.readFile(input)
local roots
if kind == ".rbxl" then
    roots = roblox.deserializePlace(content):GetChildren()
elseif kind == ".rbxm" then
    roots = roblox.deserializeModel(content)
else
    error("Unsupported binary format")
end
local buf = {'<?xml version="1.0" encoding="UTF-8"?><roblox version="4">'}
local bytes = #buf[1]
local count = 0
local function emit(s)
    bytes += #s
    assert(bytes <= 64*1024*1024, "Projection exceeds byte budget")
    table.insert(buf,s)
end
local function escape(s)
    -- XML 1.0 forbids these controls; reject rather than silently rename.
    assert(not string.find(s,"[%z\1-\8\11\12\14-\31]"),"Invalid XML control character")
    return (s:gsub("&","&amp;"):gsub("<","&lt;"):gsub(">","&gt;"):gsub('"',"&quot;"):gsub("'","&apos;"))
end
local function get(obj,key)
    local ok,v=pcall(function() return obj[key] end)
    if ok then return v end
    return nil
end
local function scalar(obj,key,tag,redact)
    local v=get(obj,key)
    if v==nil then return end
    if redact and type(v)=="string" then v=if string.match(v,"^%s*$") then "" else "nonempty" end
    local t=typeof(v)
    if t=="EnumItem" then v=v.Value elseif t~="string" and t~="number" and t~="boolean" then return end
    emit("<"..tag..' name="'..key..'">'..escape(tostring(v)).."</"..tag..">")
end
local function components(obj,key,tag,fields,extract)
    local v=get(obj,key)
    if v==nil then return end
    local ok,values=pcall(extract,v)
    if not ok then return end
    emit("<"..tag..' name="'..key..'">')
    for i,k in ipairs(fields) do emit("<"..k..">"..tostring(values[i]).."</"..k..">") end
    emit("</"..tag..">")
end
local function vec3(obj,key)
    components(obj,key,"Vector3",{"X","Y","Z"},function(v)return {v.X,v.Y,v.Z} end)
end
local function vec2(obj,key)
    components(obj,key,"Vector2",{"X","Y"},function(v)return {v.X,v.Y} end)
end
local function udim2(obj,key)
    components(obj,key,"UDim2",{"XS","XO","YS","YO"},function(v)return {v.X.Scale,v.X.Offset,v.Y.Scale,v.Y.Offset} end)
end
local function node(obj,depth)
    count+=1
    assert(count<=300000 and depth<=200,"Projection exceeds instance/depth budget")
    local cls=obj.ClassName
    emit('<Item class="'..escape(cls)..'"><Properties>')
    scalar(obj,"Name","string",false)
    if obj:IsA("BasePart") then
        scalar(obj,"Anchored","bool",false)
        scalar(obj,"CanCollide","bool",false)
        scalar(obj,"Shape","token",false)
        vec3(obj,"Size")
        components(obj,"CFrame","CoordinateFrame",{"X","Y","Z","R00","R01","R02","R10","R11","R12","R20","R21","R22"},function(v)return {v:GetComponents()} end)
    end
    if obj:IsA("GuiObject") then
        for _,key in ipairs({"Visible","Active","Interactable","ClipsDescendants","TextScaled","RichText"}) do scalar(obj,key,"bool",false) end
        for _,key in ipairs({"Rotation","TextSize","TextTransparency","BackgroundTransparency","GroupTransparency"}) do scalar(obj,key,"float",false) end
        scalar(obj,"AutomaticSize","token",false);scalar(obj,"SizeConstraint","token",false);scalar(obj,"Text","string",true);scalar(obj,"PlaceholderText","string",true)
        udim2(obj,"Size");udim2(obj,"Position");vec2(obj,"AnchorPoint")
    end
    if obj:IsA("LayerCollector") then scalar(obj,"Enabled","bool",false) end
    if cls=="UISizeConstraint" then vec2(obj,"MinSize");vec2(obj,"MaxSize") end
    if cls=="UITextSizeConstraint" then scalar(obj,"MinTextSize","int",false);scalar(obj,"MaxTextSize","int",false) end
    if cls=="UIScale" then scalar(obj,"Scale","float",false) end
    if cls=="ProximityPrompt" then
        scalar(obj,"Enabled","bool",false);scalar(obj,"MaxActivationDistance","float",false)
        scalar(obj,"ActionText","string",true);scalar(obj,"Style","token",false)
    end
    emit("</Properties>")
    for _,child in ipairs(obj:GetChildren()) do node(child,depth+1) end
    emit("</Item>")
end
for _,obj in ipairs(roots) do node(obj,1) end
emit("</roblox>")
fs.writeFile(output,table.concat(buf))
'''

@contextmanager
def xml_input(path: Path, lune: str | None = None):
    """Yield (XML path, format label); temporary projection discarded on return.

    The binary projection is a scan-only representation (not a lossless export
    and not suitable for loading into Studio). Project scripts are not executed.
    The explicitly selected executable is trusted, not a security sandbox.
    """
    suffix = path.suffix.lower()
    if suffix not in {".rbxl", ".rbxm"}:
        yield path, "studio-xml"
        return
    if not lune:
        raise ValueError("Binary place/model requires --lune <path-to-lune> or a Studio XML export (.rbxlx/.rbxmx).")
    src = path.resolve(strict=True)
    if not src.is_file():
        raise ValueError("Binary source must be a file.")
    if src.stat().st_size > MAX_INPUT_BYTES:
        raise ValueError("Binary place/model exceeds the 64 MiB input limit.")
    executable = shutil.which(lune)
    if not executable:
        raise ValueError("Lune executable not found. Supply an installed compatible binary with --lune.")
    executable = str(Path(executable).resolve())
    with tempfile.TemporaryDirectory(prefix="placesentry-conversion-") as directory:
        root = Path(directory)
        script = root / "convert.luau"
        target = root / "scan-projection.rbxlx"
        script.write_text(_CONVERT, encoding="utf-8")
        try:
            result = subprocess.run([executable, "run", str(script), str(src), str(target), suffix],
                                    cwd=root, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    timeout=90, check=False)
        except subprocess.TimeoutExpired as exc:
            raise ValueError("Lune conversion exceeded 90 seconds; try Studio XML export.") from exc
        if result.returncode != 0 or not target.is_file():
            raise ValueError("Lune could not project this binary. Use a compatible Lune version or export XML in Studio.")
        if target.stat().st_size > MAX_INPUT_BYTES:
            raise ValueError("Converted XML exceeds the 64 MiB scan limit.")
        yield target, "lune-binary-projection"
