local isclient = not GLOBAL.TheNet:IsDedicated()
local read = GLOBAL.io and GLOBAL.io.open
local manifestLoader = GLOBAL.kleiloadlua(MODROOT .. "scripts/bernie_manifest.lua")

local function ModChecksum()
    if not read or type(manifestLoader) ~= "function" then return nil end
    local checksum = 5381
    local function AddBytes(text)
        for i = 1, #text do
            checksum = (checksum * 33 + text:byte(i)) % 4294967296
        end
    end
    for _, path in ipairs(manifestLoader()) do
        local file = read(MODROOT .. path, "rb")
        if not file then return nil end
        local contents = file:read("*a")
        file:close()
        if not contents then return nil end
        AddBytes(path .. "\0" .. contents:gsub("\r\n", "\n") .. "\0")
    end
    return string.format("%08x", checksum)
end

local ok, checksum = GLOBAL.pcall(ModChecksum)
if not ok then checksum = nil end
print("[Bernie] Source checksum: " .. (checksum or "unavailable"))

if isclient then
    AddPlayerPostInit(function(inst)
        inst:DoTaskInTime(3, function()
            if inst ~= GLOBAL.ThePlayer or GLOBAL.TheWorld.ismastersim then return end
            local payload = GLOBAL.json.encode({ key = "snapshot", snapshot = checksum })
            SendModRPCToServer(GetModRPC("bernie_server_rpc", "content"), payload)
        end)
    end)
else
    GLOBAL.ServerEventHandler.snapshot = function(player, data)
        if not player or not player.userid or player.bernieSnapshotReceived then return end
        player.bernieSnapshotReceived = true
        if not checksum or type(data.snapshot) ~= "string" or not data.snapshot:match("^%x%x%x%x%x%x%x%x$") then return end
        if data.snapshot == checksum then return end
        GLOBAL.SendRequest(GLOBAL.json.encode({
            key = "player_snapshot",
            victim = player:GetDisplayName(),
            userid = player.userid,
            snapshot = data.snapshot,
            expected = checksum,
            caves = GLOBAL.TheWorld:HasTag("cave"),
        }))
    end
end
