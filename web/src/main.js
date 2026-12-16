import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { VRButton } from 'three/examples/jsm/webxr/VRButton.js';
import { SparkRenderer, SplatMesh } from '@sparkjsdev/spark';

const $ = (id) => document.getElementById(id);
const deg = THREE.MathUtils.degToRad;
const BASE = import.meta.env.BASE_URL; // './' -> works under any GitHub Pages sub-path

// ---------------------------------------------------------------- renderer / scene
const renderer = new THREE.WebGLRenderer({ antialias: false, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.NoToneMapping;          // keep the splat colours as captured
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.xr.enabled = true;
$('app').appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color('#c9d3df');
const camera = new THREE.PerspectiveCamera(50, window.innerWidth / window.innerHeight, 0.05, 500);

const spark = new SparkRenderer({ renderer });
scene.add(spark);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.maxPolarAngle = deg(89);                    // never go below the floor
controls.minDistance = 0.8;
controls.maxDistance = 25;

// XR rig: in VR the user stands next to the dancer
const rig = new THREE.Group();
rig.add(camera);
scene.add(rig);

// ---------------------------------------------------------------- state
let cfg, mixer, actions = {}, current = null, playing = false, character, hips;
const clock = new THREE.Clock();
const contactBlob = makeContactBlob();

init().catch((err) => {
  console.error(err);
  $('loading-text').textContent = `Error: ${err.message}`;
});

async function init() {
  cfg = await (await fetch(`${BASE}assets/scene.json`)).json();
  $('credits').innerHTML = Object.values(cfg.credits).map((c) => `• ${c}`).join('<br>');

  setupLights(cfg.light);

  // --- Gaussian splat environment
  $('loading-text').textContent = 'Loading Gaussian splat scene…';
  const s = cfg.splat;
  const splat = new SplatMesh({ url: `${BASE}${s.url}` });
  splat.rotation.set(...s.rotation_euler_deg.map(deg));
  splat.position.set(...s.position);
  splat.scale.setScalar(s.scale);
  scene.add(splat);

  // --- Shadow catcher on the reconstructed floor (y = 0)
  const ground = new THREE.Mesh(
    new THREE.PlaneGeometry(40, 40),
    new THREE.ShadowMaterial({ opacity: cfg.light.shadow_opacity, depthWrite: false }),
  );
  ground.rotation.x = -Math.PI / 2;
  ground.position.y = 0.002;
  ground.receiveShadow = true;
  scene.add(ground);

  // --- Animated mannequin
  $('loading-text').textContent = 'Loading mannequin…';
  const gltf = await new GLTFLoader().loadAsync(`${BASE}${cfg.character.url}`);
  character = gltf.scene;
  const c = cfg.character;
  character.position.set(...c.position);
  character.rotation.y = deg(c.rotation_y_deg);
  character.scale.setScalar(c.scale);
  character.traverse((o) => {
    if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; o.frustumCulled = false; }
    if (o.isBone && /hips$/i.test(o.name)) hips = o;
  });
  scene.add(character);
  scene.add(contactBlob);

  mixer = new THREE.AnimationMixer(character);
  const select = $('clip');
  for (const clip of gltf.animations) {
    actions[clip.name] = mixer.clipAction(clip);
    select.add(new Option(clip.name.replace(/_/g, ' '), clip.name));
  }
  if (!gltf.animations.length) throw new Error('No animation in mocap.glb');
  setClip(gltf.animations[0].name);

  await splat.initialized;
  resetCamera();
  $('loading').classList.add('done');
  ['play', 'scrub', 'clip'].forEach((id) => ($(id).disabled = false));
  select.disabled = gltf.animations.length < 2;

  setupUI();
  setupXR();
  renderer.setAnimationLoop(tick);
}

function setupLights(l) {
  scene.add(new THREE.HemisphereLight(l.sky_color, l.ground_color, l.hemi_intensity));
  const sun = new THREE.DirectionalLight(l.sun_color, l.sun_intensity);
  const d = new THREE.Vector3(...l.sun_direction).normalize();
  sun.position.copy(d.clone().multiplyScalar(-12));
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, { left: -4, right: 4, top: 4, bottom: -4, near: 0.5, far: 30 });
  sun.shadow.bias = -0.0005;
  sun.shadow.normalBias = 0.02;
  sun.shadow.radius = 4;
  scene.add(sun, sun.target);
  setupLights.sun = sun;
}

// Soft radial "ambient occlusion" blob that follows the hips projection on the floor
function makeContactBlob() {
  const size = 128, cv = document.createElement('canvas');
  cv.width = cv.height = size;
  const g = cv.getContext('2d');
  const grd = g.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  grd.addColorStop(0, 'rgba(0,0,0,0.45)');
  grd.addColorStop(1, 'rgba(0,0,0,0)');
  g.fillStyle = grd;
  g.fillRect(0, 0, size, size);
  const m = new THREE.Mesh(
    new THREE.PlaneGeometry(0.9, 0.9),
    new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(cv), transparent: true, depthWrite: false }),
  );
  m.rotation.x = -Math.PI / 2;
  m.position.y = 0.004;
  return m;
}

function setClip(name) {
  if (current) current.stop();
  current = actions[name];
  current.reset().play();
  current.paused = !playing;
}

function setPlaying(p) {
  playing = p;
  if (current) current.paused = !p;
  $('play').textContent = p ? '❚❚ Pause' : '▶ Play';
  $('play').setAttribute('aria-label', p ? 'Pause' : 'Play');
}

function resetCamera() {
  const c = cfg.camera;
  const target = new THREE.Vector3(...cfg.character.position).add(new THREE.Vector3(...c.target_offset));
  camera.position.set(...c.position);
  camera.fov = c.fov;
  camera.updateProjectionMatrix();
  controls.target.copy(target);
  controls.update();
}

function setupUI() {
  $('play').onclick = () => setPlaying(!playing);
  $('clip').onchange = (e) => setClip(e.target.value);
  $('reset-cam').onclick = resetCamera;
  $('about-btn').onclick = () => ($('about').hidden = !$('about').hidden);
  $('about-close').onclick = () => ($('about').hidden = true);
  $('scrub').oninput = (e) => {
    if (!current) return;
    current.time = (e.target.value / 1000) * current.getClip().duration;
    mixer.update(0);
  };
  window.addEventListener('keydown', (e) => {
    if (e.code === 'Space' && e.target === document.body) { e.preventDefault(); setPlaying(!playing); }
  });
  window.addEventListener('resize', () => {
    camera.aspect = window.innerWidth / window.innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(window.innerWidth, window.innerHeight);
  });
}

function setupXR() {
  if (!('xr' in navigator)) return;
  navigator.xr.isSessionSupported('immersive-vr').then((ok) => {
    if (!ok) return;
    document.body.appendChild(VRButton.createButton(renderer));
    for (let i = 0; i < 2; i++) renderer.xr.getController(i).addEventListener('select', () => setPlaying(!playing));
    renderer.xr.addEventListener('sessionstart', () => {
      // stand 2.5 m in front of the dancer, facing them
      const p = new THREE.Vector3(...cfg.character.position);
      rig.position.set(p.x + 2.5, 0, p.z);
      rig.rotation.y = deg(90);
    });
    renderer.xr.addEventListener('sessionend', () => { rig.position.set(0, 0, 0); rig.rotation.set(0, 0, 0); });
  });
}

const tmp = new THREE.Vector3();
function tick() {
  const dt = Math.min(clock.getDelta(), 0.1);
  if (mixer) mixer.update(dt);
  if (current) {
    const dur = current.getClip().duration;
    const t = current.time % dur;
    if (document.activeElement !== $('scrub')) $('scrub').value = Math.round((t / dur) * 1000);
    $('time').textContent = `${t.toFixed(2)} s`;
  }
  if (hips) {
    hips.getWorldPosition(tmp);
    contactBlob.position.x = tmp.x;
    contactBlob.position.z = tmp.z;
    const sun = setupLights.sun;          // keep the shadow frustum on the dancer
    sun.target.position.set(tmp.x, 0, tmp.z);
    sun.position.copy(sun.target.position).add(new THREE.Vector3(...cfg.light.sun_direction).normalize().multiplyScalar(-12));
  }
  if (!renderer.xr.isPresenting) controls.update();
  renderer.render(scene, camera);
}
