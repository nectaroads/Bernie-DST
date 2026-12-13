if GLOBAL.TheNet:IsDedicated() then return end

local function EnforceCameraLimits(camera)
    local player = GLOBAL.ThePlayer
    local world = GLOBAL.TheWorld
    if not player or not world or camera.target ~= player or camera.cutscene or camera.paused then return end
    local classified = player.player_classified
    if classified and classified.isaerialcamera and classified.isaerialcamera:value() then return end

    local caves = world:HasTag("cave")
    local maxDistance = caves and 35 or 50
    local minPitch = caves and 25 or 30
    local maxPitch = caves and 40 or 60

    if camera.extramaxdist ~= 0 then camera:SetExtraMaxDistance(0) end
    camera.mindist = 15
    camera.maxdist = maxDistance
    camera.mindistpitch = minPitch
    camera.maxdistpitch = maxPitch
    camera.fov = 35
    camera.distancetarget = math.min(maxDistance, math.max(15, camera.distancetarget))
    camera.distance = math.min(maxDistance, math.max(15, camera.distance))
    if camera.pitch then
        camera.pitch = math.min(maxPitch, math.max(minPitch, camera.pitch))
    end
end

AddClassPostConstruct("cameras/followcamera", function(camera)
    camera.bernieVisionGuard = true
    local update = camera.Update
    function camera:Update(...)
        EnforceCameraLimits(self)
        return update(self, ...)
    end

    local apply = camera.Apply
    function camera:Apply(...)
        EnforceCameraLimits(self)
        return apply(self, ...)
    end
end)

AddPlayerPostInit(function(inst)
    inst:DoPeriodicTask(0.25, function()
        if inst ~= GLOBAL.ThePlayer then return end
        local vision = inst.components.playervision
        if not vision then return end

        local inventory = inst.replica.inventory
        local equipmentGrantsVision = inventory and inventory:EquipHasTag("nightvision")
        local gameGrantsVision = vision.forcednightvisionstack and vision.forcednightvisionstack[1] ~= nil

        if vision.nightvision and not equipmentGrantsVision then
            vision.nightvision = false
            vision:UpdateCCTable()
            if not vision.forcenightvision then inst:PushEvent("nightvision", false) end
        end
        if vision.forcenightvision and not gameGrantsVision then
            vision:ForceNightVision(false)
        end
        if GLOBAL.TheCamera and GLOBAL.TheCamera.bernieVisionGuard then
            EnforceCameraLimits(GLOBAL.TheCamera)
        end
    end)
end)
