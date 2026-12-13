print('[Bernie] Starting Client-Hud module')

local isclient = not GLOBAL.TheNet:IsDedicated()

local config = GLOBAL.LoadConfig("clienthud.lua")

if isclient then
    local TextListPopup = require("screens/redux/textlistpopup")
    local links = {}
    GLOBAL.ClientEventHandler.links = function(data)
        links.discord = type(data.discord) == "string" and data.discord:match("^https://") and data.discord or nil
        links.github = type(data.github) == "string" and data.github:match("^https://") and data.github or nil
    end

    -- Show Screens
    local function CookString(str, player)
        if not str then return false end
        str = tostring(str)
        local name = nil
        local prefab = nil
        local userid = nil
        if player then
            name = player:GetDisplayName()
            prefab = player.prefab
            userid = player.userid
        else
            name = GLOBAL.TheNet:GetLocalUserName()
        end
        str = str:gsub("%%player%%", function() return name or "Sobrevivente" end)
        str = str:gsub("%%prefab%%", function() return prefab or "" end)
        str = str:gsub("%%userid%%", function() return userid or "" end)
        return str
    end

    function ShowWelcomeMessage()
        if not config or not config.join then return end
        local title = CookString(config.join.title, GLOBAL.ThePlayer)
        local description = CookString(config.join.description, GLOBAL.ThePlayer)
        GLOBAL.TheFrontEnd:PushScreen(require("screens/bigpopupdialog")(title, description, { { text = config.leave, cb = function() GLOBAL.DoRestart(true) end }, { text = config.accept, cb = function() GLOBAL.TheFrontEnd:PopScreen() end } }))
    end

    local rankfillings = {}

    local function ShowGuidebookPage(target, pageindex)
        local pages = config and config[target]
        if not pages then return end
        local linkItems = {}
        if target == "guidebook" then
            for _, link in ipairs({ { "Discord", links.discord }, { "GitHub", links.github } }) do
                local url = link[2]
                if url then
                    table.insert(linkItems, { text = link[1], onclick = function() GLOBAL.VisitURL(url) end })
                end
            end
        end
        local total = #pages + (#linkItems > 0 and 1 or 0)
        if pageindex > total then return end
        local page = pages[pageindex] or { title = "Links da comunidade" }
        local items, buttons = pageindex > #pages and linkItems or {}, {}
        for _, line in ipairs(page.description or {}) do
            table.insert(items, { text = CookString(line, GLOBAL.ThePlayer) })
        end
        for _, line in ipairs(target == "rank" and rankfillings[pageindex] or {}) do
            table.insert(items, { text = line })
        end

        local popup
        local function Navigate(label, offset)
            table.insert(buttons, { text = label, cb = function()
                GLOBAL.TheFrontEnd:PopScreen(popup)
                ShowGuidebookPage(target, pageindex + offset)
            end })
        end
        if pageindex > 1 then Navigate("Anterior", -1) end
        if pageindex < total then Navigate("Próxima", 1) end
        table.insert(buttons, {
            text = "Fechar",
            cb = function() GLOBAL.TheFrontEnd:PopScreen(popup) end,
            controller_control = GLOBAL.CONTROL_CANCEL,
        })
        local body = string.format("%d / %d", pageindex, total)
        popup = TextListPopup(items, CookString(page.title, GLOBAL.ThePlayer), body, buttons, nil, true)
        GLOBAL.TheFrontEnd:PushScreen(popup)
    end

    local function BuildRankFilling(data, key)
        local filling = {}
        local leaderboard
        local rankkey
        if key == "points" then
            leaderboard = data.pointsleaderboard
            rankkey = "pointrank"
        elseif key == "oinks" then
            leaderboard = data.oinksleaderboard
            rankkey = "oinkrank"
        else
            return filling
        end
        local found = false
        if leaderboard then
            for i, entry in ipairs(leaderboard) do
                local num = i < 10 and "0" .. tostring(i) or tostring(i)
                local line = num .. ". " .. tostring(entry.name or "Unknown") .. " | " .. tostring(entry[key] or 0)
                if i <= 10 then
                    table.insert(filling, line)
                    if data.player and entry.userid == data.player.userid then found = true end
                end
            end
        end
        if not found and data.player then
            table.insert(filling, tostring(data.player[rankkey] or "?") .. ". " .. tostring(data.player.name or "Você") .. " | " .. tostring(data.player[key] or 0))
        end
        return filling
    end

    GLOBAL.ClientEventHandler.rank = function(data)
        rankfillings[2] = BuildRankFilling(data, "points")
        rankfillings[3] = BuildRankFilling(data, "oinks")
    end

    AddPrefabPostInit("world", function(inst)
        inst:ListenForEvent("entercharacterselect", ShowWelcomeMessage)
        local function BindGuideKey(key, target)
            local handler = GLOBAL.TheInput:AddKeyUpHandler(key, function()
                local player = GLOBAL.ThePlayer
                if player and player.HUD and GLOBAL.TheFrontEnd:GetActiveScreen() == player.HUD then
                    ShowGuidebookPage(target, 1)
                end
            end)
            inst:ListenForEvent("onremove", function() handler:Remove() end)
        end
        BindGuideKey(GLOBAL.KEY_F1, "guidebook")
        BindGuideKey(GLOBAL.KEY_F2, "rank")
        inst:ListenForEvent("playeractivated", function(_, player)
            if player ~= GLOBAL.ThePlayer then return end
            rankfillings = {}
            links = {}
            GLOBAL.ShowCustomMessage({ type = "server", message = "F1 abre o guia do servidor. F2 exibe o ranking." })
        end)
    end)
else
    GLOBAL.HandleShardFunction.links = function(data)
        for _, player in ipairs(GLOBAL.AllPlayers) do
            if player.userid then
                SendModRPCToClient(GetClientModRPC("bernie_client_rpc", "content"), player.userid, GLOBAL.json.encode(data))
            end
        end
    end

    GLOBAL.HandleShardFunction.rank = function(data)
        if not data or not data.userid then return end
        for _, player in ipairs(GLOBAL.AllPlayers) do
            if player and player:IsValid() and player.userid == data.userid then
                SendModRPCToClient(GetClientModRPC("bernie_client_rpc", "content"), player.userid, GLOBAL.json.encode(data))
                return
            end
        end
    end
end
