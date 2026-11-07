three.js r133.1 (MIT) https://github.com/mrdoob/three.js

three-platformize 1.133.3 (MIT) https://github.com/deepkolos/three-platformize

Build command:

    esbuild avatar-entry.js --bundle --format=cjs --platform=browser --target=es2018 --minify --define:process.env.NODE_ENV='"production"' --outfile=three.js

Entry exports THREE, GLTFLoader and WechatPlatform, and bundles regenerator-runtime (needed because miniprogram-ci transpiles async functions to regenerator). Bundled output is committed because the mini program upload step packs source files directly.
