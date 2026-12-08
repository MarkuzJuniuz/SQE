package.path = package.path ..';./Scripts/DemoScenes/?.lua;'
local sceneEnvironment = require("demosceneEnvironment")

scene = {}

-- SQE (DCSMENU-LAUNCH, Experimental setting "Black VR Scene When SQE Starts DCS"): a plain dark VR scene in place of the stock one (the Su-27, the shelter,
-- the light). SQE writes this file over Scripts\DemoScenes\sceneVR.lua just before it starts DCS, keeps the stock file as sceneVR.lua.sqe.bak, and puts
-- the stock file back when that DCS has exited or when SQE closes. The hangar picture round the menu (environment map Bazar/Graphics/VRMainScene.dds) is
-- replaced by sqe-black-cube.dds next to this file: a black cube, one pixel per face.

function loadScene(scenePtr)
	sceneAPI = sceneEnvironment.getInterface(scenePtr)
	sceneAPI:setUpdateFunc('sceneVRUpdate')
	sceneAPI:setSun(math.rad(-90), math.rad(0)) -- sun below the horizon (stock line)

	local cam_level = 1.8

	scene.cam		= sceneAPI:addCamera(3, cam_level , 3)
	scene.cam:setFarClip(1000.0)
	scene.cam:setFov(90)
	scene.cam.transform:lookAtPoint(-10.0, cam_level, 0);

	scene.cam:setActive()

	-- Black surroundings. Set after the camera and inside pcall, so a refused path cannot break the menu.
	-- The path is relative to the DCS folder, like the stock Bazar/Graphics/... one. If the black cube is refused, the stock map is loaded at amount 0
	-- (the stock amount is 0.9).
	local black_ok = pcall(function()
		sceneAPI:setEnvironmentMap("Scripts/DemoScenes/sqe-black-cube.dds", 0.9)
	end)
	if not black_ok then
		pcall(function()
			sceneAPI:setEnvironmentMap("Bazar/Graphics/VRMainScene.dds", 0)
		end)
	end

	preloadList = {}
	sceneAPI:waitForModels(preloadList)
end

function sceneVRUpdate(t, dt)

end
