local UEHelpers = require("UEHelpers")

local FULL, SILENT, DIP = 400, 4000, 0.15
local SETTINGS = os.getenv("LOCALAPPDATA") .. "\\TadpoleRadio\\settings.txt"

local function readSettings()
    local f = io.open(SETTINGS, "r")
    if not f then return end
    local a, b, c = f:read("*n", "*n", "*n")
    f:close()
    if a and b and c and b > a then FULL, SILENT, DIP = a, b, c end
end
local FILE = os.getenv("TEMP") .. "\\tadpole_radio.txt"

local tadpole, radioOn, count, last = nil, true, 0, nil
local sitting = false
local pan = 0  -- -1 is left, 1 is right
local back = 0  -- 1 means the Tadpole is right behind you

local function log(t) print("[TadpoleRadio] " .. t .. "\n") end
local function valid(o) return o and o:IsValid() end
local function isTadpole(o) return valid(o) and o:GetFullName():find("Tadpole") ~= nil end

local function level()
    sitting = false
    pan = 0
    back = 0
    local c = UEHelpers.GetPlayerController()
    if not valid(c) or not valid(c.Pawn) then return -1 end
    local pawn = c.Pawn
    local parent = pawn:GetAttachParentActor()
    local inside = nil
    if isTadpole(pawn) then inside = pawn elseif isTadpole(parent) then inside = parent end

    if inside then tadpole = inside; sitting = true end
    if not radioOn or not valid(tadpole) then return -1 end
    if inside then return 1 end

    local a, b = pawn:K2_GetActorLocation(), tadpole:K2_GetActorLocation()
    local d = math.sqrt((a.X - b.X)^2 + (a.Y - b.Y)^2 + (a.Z - b.Z)^2)
    local behind = 0
    local yaw = c.PlayerCameraManager:GetCameraRotation().Yaw
    local dx, dy = b.X - a.X, b.Y - a.Y
    local flat = math.sqrt(dx * dx + dy * dy)
    if flat > 1 then
        local r = math.rad(yaw)
        pan = (dy * math.cos(r) - dx * math.sin(r)) / flat
        pan = pan * math.min(1, d / FULL)  -- gentle when right next to it
        local ahead = (dx * math.cos(r) + dy * math.sin(r)) / flat
        behind = math.max(0, -ahead) * math.min(1, d / FULL)
        back = behind
    end
    return math.max(0, math.min(1, (SILENT - d) / (SILENT - FULL))) ^ 1.2 * (1 - DIP * behind)
end

local function update()
    readSettings()
    local ok, v = pcall(level)
    if not ok then log("Error: " .. tostring(v)); v = -1 end
    local state = v < 0 and "off" or (v == 1 and "full" or "fading")
    if state ~= last then log("Radio: " .. state); last = state end
    count = count + 1
    local f = io.open(FILE, "w")
    if f then f:write(count .. " " .. string.format("%.2f", v) .. " " .. (sitting and 1 or 0) .. " " .. string.format("%.2f", pan) .. " " .. string.format("%.2f", back)); f:close() end
end

-- start the hidden helper along with the game
os.execute('start "" pyw -3.11 "' .. os.getenv("LOCALAPPDATA") .. '\\TadpoleRadio\\helper.py"')

LoopAsync(100, function()
    ExecuteInGameThread(update)
    return false
end)

RegisterKeyBind(Key.F6, function()
    radioOn = not radioOn
    log("Radio switched " .. (radioOn and "on" or "off"))
end)

RegisterKeyBind(Key.F8, function()
    ExecuteInGameThread(function()
        local c = UEHelpers.GetPlayerController()
        if not valid(c) or not valid(c.Pawn) then return log("No player") end
        log("Controlling: " .. c.Pawn:GetFullName())
        local p = c.Pawn:GetAttachParentActor()
        log("Attached to: " .. (valid(p) and p:GetFullName() or "nothing"))
    end)
end)

log("Loaded")
