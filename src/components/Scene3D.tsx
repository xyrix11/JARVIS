import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import type { SceneObj } from "../api";

function labelSprite(text: string) {
  const c = document.createElement("canvas");
  c.width = 256; c.height = 64;
  const g = c.getContext("2d")!;
  g.font = "600 28px Segoe UI, sans-serif"; g.textAlign = "center"; g.textBaseline = "middle";
  g.lineWidth = 6; g.strokeStyle = "rgba(0,0,0,.85)"; g.strokeText(text, 128, 32);
  g.fillStyle = "#ffe9bf"; g.fillText(text, 128, 32);
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), depthTest: false, transparent: true }));
  sp.scale.set(2.4, 0.6, 1);
  return sp;
}

// Draws a lesson's scene description (data only) with three.js. Drag to rotate, scroll to zoom.
export default function Scene3D({ objects, links }: { objects: SceneObj[]; links: string[][] }) {
  const host = useRef<HTMLDivElement>(null);
  const [fail, setFail] = useState("");

  useEffect(() => {
    const el = host.current!;
    let renderer: THREE.WebGLRenderer;
    try { renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true }); }
    catch { setFail("3D graphics are not available on this computer."); return; }
    setFail("");
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(el.clientWidth, el.clientHeight);
    el.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(50, el.clientWidth / el.clientHeight, 0.1, 300);
    scene.add(new THREE.AmbientLight(0xffffff, 0.7));
    const key = new THREE.DirectionalLight(0xffffff, 1.1); key.position.set(5, 8, 6); scene.add(key);
    const fill = new THREE.PointLight(0xffb52e, 0.8, 60); fill.position.set(-6, -3, 6); scene.add(fill);

    const geos: Record<string, THREE.BufferGeometry> = {
      sphere: new THREE.SphereGeometry(0.5, 32, 24), box: new THREE.BoxGeometry(1, 1, 1), cylinder: new THREE.CylinderGeometry(0.5, 0.5, 1, 32),
      cone: new THREE.ConeGeometry(0.5, 1, 32), torus: new THREE.TorusGeometry(0.5, 0.18, 16, 48),
    };
    const mats: THREE.Material[] = [];
    const sprites: THREE.Sprite[] = [];
    const meshes = new Map<string, THREE.Mesh>();
    const defs = new Map<string, SceneObj>();
    let reach = 4;

    objects.forEach((o) => {
      const col = new THREE.Color(o.color);
      const mat = new THREE.MeshStandardMaterial({ color: col, emissive: o.glow ? col : 0x000000, emissiveIntensity: o.glow ? 0.9 : 0, metalness: 0.25, roughness: 0.45, transparent: o.opacity !== undefined && o.opacity < 1, opacity: o.opacity ?? 1 });
      mats.push(mat);
      const mesh = new THREE.Mesh(geos[o.shape] || geos.sphere, mat);
      const s = Array.isArray(o.size) ? o.size : [o.size, o.size, o.size];
      mesh.scale.set(s[0], s[1], s[2]);
      mesh.position.set(o.position[0], o.position[1], o.position[2]);
      scene.add(mesh); meshes.set(o.id, mesh); defs.set(o.id, o);
      reach = Math.max(reach, Math.hypot(...o.position) + (o.orbit?.radius ?? 0) + Math.max(...s));
      if (o.label) { const sp = labelSprite(o.label); sp.userData = { id: o.id, lift: Math.max(...s) * 0.55 + 0.45 }; scene.add(sp); sprites.push(sp); }
    });

    const rings: [THREE.LineLoop, string][] = [];
    objects.forEach((o) => {
      if (!o.orbit) return;
      const pts = Array.from({ length: 96 }, (_, i) => new THREE.Vector3(Math.cos((i / 96) * Math.PI * 2) * o.orbit!.radius, 0, Math.sin((i / 96) * Math.PI * 2) * o.orbit!.radius));
      const ring = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(pts), new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.12 }));
      scene.add(ring); rings.push([ring, o.orbit.around]);
    });

    const lines = links.filter((l) => l.length >= 2).map((l) => {
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(l.length * 3), 3));
      const line = new THREE.Line(g, new THREE.LineBasicMaterial({ color: 0xfff2d0, transparent: true, opacity: 0.6 }));
      scene.add(line);
      return { line, ids: l };
    });

    const dist = reach * 2.2 + 3;
    camera.position.set(0, dist * 0.35, dist);
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true; controls.autoRotate = true; controls.autoRotateSpeed = 0.9; controls.minDistance = 2; controls.maxDistance = 140;

    const clock = new THREE.Clock();
    let raf = 0;
    const frame = () => {
      const t = clock.getElapsedTime();
      objects.forEach((o, i) => {
        const m = meshes.get(o.id)!;
        if (o.orbit) {
          const p = meshes.get(o.orbit.around);
          if (p) { const a = t * o.orbit.speed + i * 1.3; m.position.set(p.position.x + Math.cos(a) * o.orbit.radius, p.position.y + o.position[1], p.position.z + Math.sin(a) * o.orbit.radius); }
        }
        if (o.spin) m.rotation.y += o.spin * 0.01;
      });
      rings.forEach(([r, id]) => { const p = meshes.get(id); if (p) r.position.copy(p.position); });
      lines.forEach(({ line, ids }) => {
        const attr = line.geometry.getAttribute("position") as THREE.BufferAttribute;
        ids.forEach((id, i) => { const m = meshes.get(id); if (m) attr.setXYZ(i, m.position.x, m.position.y, m.position.z); });
        attr.needsUpdate = true;
      });
      sprites.forEach((sp) => { const m = meshes.get(sp.userData.id); if (m) sp.position.set(m.position.x, m.position.y + sp.userData.lift, m.position.z); });
      controls.update();
      renderer.render(scene, camera);
      raf = requestAnimationFrame(frame);
    };
    frame();

    const ro = new ResizeObserver(() => {
      if (!el.clientWidth || !el.clientHeight) return;
      renderer.setSize(el.clientWidth, el.clientHeight);
      camera.aspect = el.clientWidth / el.clientHeight; camera.updateProjectionMatrix();
    });
    ro.observe(el);

    return () => {
      cancelAnimationFrame(raf); ro.disconnect(); controls.dispose();
      Object.values(geos).forEach((g) => g.dispose()); mats.forEach((m) => m.dispose());
      sprites.forEach((s) => { (s.material as THREE.SpriteMaterial).map?.dispose(); s.material.dispose(); });
      renderer.dispose(); renderer.domElement.remove();
    };
  }, [objects, links]);

  return <div className="scene3d" ref={host}>{fail && <p className="dim" style={{ padding: 20 }}>{fail}</p>}</div>;
}
