import path from 'path';
import { execFileSync } from 'node:child_process';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import proxyOptions from './proxyOptions';

const workspaceRoot = path.resolve(__dirname, '../../..');
const repositoryRoot = path.resolve(__dirname, '..');

const gitValue = (...args: string[]) => {
	try {
		return execFileSync('git', args, { cwd: repositoryRoot, encoding: 'utf8', timeout: 3000, stdio: ['ignore', 'pipe', 'ignore'] }).trim();
	} catch {
		return null;
	}
};

const releaseMetadata = () => ({
	git_sha: gitValue('rev-parse', 'HEAD'),
	dirty: gitValue('status', '--porcelain', '--untracked-files=no', '--', '.', ':(exclude)nexgen_msp/public/frontend', ':(exclude)nexgen_msp/www/msp.html') !== '',
	built_at: new Date().toISOString(),
});

// https://vitejs.dev/config/
// the build is served from the app's asset folder, the dev server from the root
export default defineConfig(({ command }) => ({
	base: command === 'build' ? '/assets/nexgen_msp/frontend/' : '/',
	plugins: [react(), tailwindcss(), {
		name: 'msp-release-identity',
		apply: 'build',
		generateBundle() {
			this.emitFile({ type: 'asset', fileName: 'release.json', source: JSON.stringify(releaseMetadata(), null, 2) });
		},
	}],
	server: {
		port: 8085,
		host: '0.0.0.0',
		fs: {
			allow: [workspaceRoot],
		},
		proxy: proxyOptions,
	},
	resolve: {
		alias: {
			'@': path.resolve(__dirname, 'src'),
		},
	},
	build: {
		outDir: '../nexgen_msp/public/frontend',
		emptyOutDir: true,
		target: 'es2015',
	},
}));
