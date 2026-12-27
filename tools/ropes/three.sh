#!/bin/sh
# Makes static/play/js/ropes/three.js: the parts of three.js that view.js uses,
# in one plain script (a module can't be loaded from a file inside the app).
set -e
cd "$(mktemp -d)"
npm init -y > /dev/null
npm install --no-audit --no-fund three@0.170.0 esbuild@0.24.2
# The ids it gives its objects come from Math.random(), which code scanning
# rightly dislikes. Any source of numbers will do, so take the browser's own.
sed -i.bak 's/const d\([0-3]\) = Math.random() \* 0xffffffff | 0;/const d\1 = crypto.getRandomValues(new Uint32Array(1))[0] | 0;/' \
  node_modules/three/build/three.module.js
test "$(grep -c 'crypto.getRandomValues' node_modules/three/build/three.module.js)" = 4
cat > entry.js <<'JS'
export {
  BoxGeometry,
  BufferAttribute,
  BufferGeometry,
  CanvasTexture,
  Color,
  CylinderGeometry,
  DirectionalLight,
  DynamicDrawUsage,
  EquirectangularReflectionMapping,
  ExtrudeGeometry,
  Group,
  HemisphereLight,
  CircleGeometry,
  Mesh,
  MeshBasicMaterial,
  MeshPhysicalMaterial,
  MeshStandardMaterial,
  NeutralToneMapping,
  PCFSoftShadowMap,
  PerspectiveCamera,
  Plane,
  PMREMGenerator,
  Raycaster,
  RepeatWrapping,
  SRGBColorSpace,
  Scene,
  Shape,
  ShapeGeometry,
  SphereGeometry,
  TorusGeometry,
  Vector2,
  Vector3,
  WebGLRenderer,
} from 'three';
JS
npx esbuild entry.js --bundle --minify --format=iife --global-name=ROPE3 --target=es2020 --legal-comments=inline \
  --banner:js="/* three.js r170, MIT licence, only the parts view.js uses. Made by tools/ropes/three.sh. */" \
  --outfile="$OLDPWD/static/play/js/ropes/three.js"
