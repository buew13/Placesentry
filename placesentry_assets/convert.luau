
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
