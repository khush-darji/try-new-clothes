/**
 * TNC-40: an immersive-VR scene for a GLB (a saved look or my avatar) on WebXR headsets.
 *
 * <model-viewer> only offers AR sessions, so VR uses three.js directly. The session is requested
 * first, while the click still counts as user activation; three.js is loaded only after that, so
 * pages that never enter VR don't download it.
 */

type XRSystemLike = {
  isSessionSupported(mode: string): Promise<boolean>;
  requestSession(mode: string, init?: { optionalFeatures?: string[] }): Promise<XRSession>;
};

function xrSystem(): XRSystemLike | undefined {
  if (typeof navigator === "undefined") return undefined;
  return (navigator as Navigator & { xr?: XRSystemLike }).xr;
}

/** True when this browser can start an immersive-VR session (a connected headset). */
export async function vrSupported(): Promise<boolean> {
  try {
    return (await xrSystem()?.isSessionSupported("immersive-vr")) ?? false;
  } catch {
    return false;
  }
}

/**
 * Start VR and show the model about 1.5 m in front of the viewer, standing on a floor.
 * Resolves once the session has started; cleans itself up when the session ends.
 */
export async function enterVr(src: string): Promise<void> {
  const xr = xrSystem();
  if (!xr) throw new Error("This browser does not support WebXR.");
  const session = await xr.requestSession("immersive-vr", { optionalFeatures: ["local-floor"] });

  const [THREE, { GLTFLoader }] = await Promise.all([
    import("three"),
    import("three/examples/jsm/loaders/GLTFLoader.js"),
  ]);
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.xr.enabled = true;
  renderer.xr.setReferenceSpaceType("local-floor");
  renderer.outputColorSpace = THREE.SRGBColorSpace;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0xefe9e1);
  scene.add(new THREE.HemisphereLight(0xffffff, 0x8d7b6a, 2.2));
  const sun = new THREE.DirectionalLight(0xffffff, 1.5);
  sun.position.set(1, 3, 2);
  scene.add(sun);
  const floor = new THREE.Mesh(new THREE.CircleGeometry(3, 48), new THREE.MeshStandardMaterial({ color: 0xd8cfc4 }));
  floor.rotation.x = -Math.PI / 2;
  scene.add(floor);
  const camera = new THREE.PerspectiveCamera(70, 1, 0.05, 50);

  const cleanup = () => {
    renderer.setAnimationLoop(null);
    renderer.dispose();
    renderer.domElement.remove();
  };
  session.addEventListener("end", cleanup, { once: true });

  try {
    await renderer.xr.setSession(session);
    const gltf = await new GLTFLoader().loadAsync(src);
    const model = gltf.scene;
    // Stand the model on the floor, centred, 1.5 m ahead (the viewer looks down -z).
    const box = new THREE.Box3().setFromObject(model);
    const centre = box.getCenter(new THREE.Vector3());
    model.position.set(-centre.x, -box.min.y, -1.5 - centre.z);
    scene.add(model);
    renderer.setAnimationLoop(() => renderer.render(scene, camera));
  } catch (e) {
    await session.end().catch(() => undefined);
    throw e;
  }
}
