import process from 'node:process';
import { defineConfig, loadEnv } from 'vite-plus';
import { fmt, lint } from '@soybeanjs/oxc-config';
import { getBuildTime } from './build/config';
import { setupVitePlugins } from './build/plugins';

export default defineConfig(configEnv => {
  const viteEnv = loadEnv(configEnv.mode, process.cwd()) as unknown as Env.ImportMeta;

  const buildTime = getBuildTime();

  return {
    base: viteEnv.VITE_BASE_URL,
    staged: {
      '*': 'vp check --fix'
    },
    lint,
    fmt: {
      ...fmt,
      ignorePatterns: [
        'CHANGELOG.md',
        'src/typings/components.d.ts',
        'src/typings/elegant-router.d.ts',
        'src/router/elegant'
      ]
    },
    resolve: {
      tsconfigPaths: true
    },
    css: {
      preprocessorOptions: {
        scss: {
          api: 'modern-compiler',
          additionalData: `@use "@/styles/scss/global.scss" as *;`
        }
      }
    },
    plugins: setupVitePlugins(viteEnv, buildTime),
    define: {
      BUILD_TIME: JSON.stringify(buildTime)
    },
    server: {
      host: '0.0.0.0',
      port: 25518,
      open: false,
      allowedHosts: ['.monkeycode-ai.online'],
      proxy: {
        '/api': {
          target: 'http://localhost:25519',
          changeOrigin: true
        },
        '/uploads': {
          target: 'http://localhost:25519',
          changeOrigin: true
        },
        '/proxy-default': {
          target: 'http://localhost:25519',
          changeOrigin: true,
          rewrite: path => path.replace(/^\/proxy-default/, '')
        }
      }
    },
    preview: {
      port: 9725
    },
    build: {
      outDir: '../server/public',
      emptyOutDir: true,
      reportCompressedSize: false,
      sourcemap: viteEnv.VITE_SOURCE_MAP === 'Y',
      commonjsOptions: {
        ignoreTryCatch: false
      }
    }
  };
});
