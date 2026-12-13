-- Keep Klei's soul targeting and skill effects. Change only the healing and hop rules.
local soulRange = 36
local groupLoss = GLOBAL.TUNING.WORTOX_SOULHEAL_LOSS_PER_PLAYER
GLOBAL.TUNING.WORTOX_SOULHEAL_LOSS_PER_PLAYER = groupLoss * 1.5

for _, action in ipairs({ GLOBAL.ACTIONS.BLINK, GLOBAL.ACTIONS.BLINK_MAP }) do
    local original = action.fn
    action.fn = function(act)
        if act.invobject == nil and act.doer and act.doer.prefab == "wortox" then
            local target = act:GetActionPoint()
            if not target or act.doer:GetDistanceSqToPoint(target:Get()) > soulRange * soulRange then
                return false
            end
        end
        return original(act)
    end
end

local vulnerableStates = {
    wortox = { portal_jumpin = true, portal_jumpout = true },
    wanda = { pocketwatch_warpback = true, pocketwatch_warpback_pst = true },
}

AddComponentPostInit("health", function(health)
    local originalDelta = health.DoDelta
    function health:DoDelta(amount, overtime, cause, ...)
        if amount > 0 and (cause == "wortox_soul" or cause == "wortox_soul_spawn")
            and self.inst:HasTag("player") and not self:IsDead() then
            self.bernieSoulHeal = (self.bernieSoulHeal or 0) + amount * 2 / 3
            if not self.bernieSoulTask then
                self.bernieSoulTask = self.inst:DoPeriodicTask(1, function()
                    if not self:IsDead() and not self.inst:HasTag("playerghost") and self.bernieSoulHeal > 0 and self:IsHurt() then
                        local tick = math.min(1, self.bernieSoulHeal)
                        self.bernieSoulHeal = self.bernieSoulHeal - tick
                        originalDelta(self, tick, true, "bernie_soul_heal")
                    else
                        self.bernieSoulTask:Cancel()
                        self.bernieSoulTask = nil
                        self.bernieSoulHeal = nil
                    end
                end)
            end
            return 0
        end
        return originalDelta(self, amount, overtime, cause, ...)
    end

    local originalInvincible = health.SetInvincible
    function health:SetInvincible(value, ...)
        local states = vulnerableStates[self.inst.prefab]
        local state = self.inst.sg and self.inst.sg.currentstate
        if value and states and state and states[state.name] then
            self.inst.sg:RemoveStateTag("noattack")
            return
        end
        return originalInvincible(self, value, ...)
    end
end)

AddStategraphPostInit("wilson", function(sg)
    for character, states in pairs(vulnerableStates) do
        for name in pairs(states) do
            local state = sg.states[name]
            if state and state.onenter then
                local original = state.onenter
                local prefab = character
                state.onenter = function(inst, ...)
                    original(inst, ...)
                    if inst.prefab == prefab and inst.sg.currentstate == state then
                        inst.sg:RemoveStateTag("noattack")
                    end
                end
            end
        end
    end
end)
