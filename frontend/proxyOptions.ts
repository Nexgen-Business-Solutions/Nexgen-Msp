import { existsSync, readFileSync } from 'node:fs';
import path from 'node:path';

// A production build is independent of a developer's bench directory. Read the
// optional local configuration only when it exists; dev defaults to Frappe's port.
const configPath = path.resolve(__dirname, '../../../sites/common_site_config.json');
const localConfig = existsSync(configPath)
  ? JSON.parse(readFileSync(configPath, 'utf8')) as { webserver_port?: number }
  : {};
const webserverPort = Number(process.env.MSP_DEV_SERVER_PORT ?? localConfig.webserver_port ?? 8000);

export default {
  '^/(app|api|assets|files|private)': {
    target: `http://127.0.0.1:${webserverPort}`,
    ws: true,
    router: function (req: { headers: { host: string } }) {
      const siteName = req.headers.host.split(':')[0];
      return `http://${siteName}:${webserverPort}`;
    },
  },
};
