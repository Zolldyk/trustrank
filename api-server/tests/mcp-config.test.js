/**
 * MCP Configuration Tests
 * Validates mcp-config.json structure and integration
 */

const { validateMCPConfig } = require('./validate-mcp-config');
const fs = require('fs');
const path = require('path');

describe('MCP Configuration', () => {
  describe('validate-mcp-config script', () => {
    it('should validate mcp-config.json successfully', () => {
      expect(() => validateMCPConfig()).not.toThrow();
    });

    it('should contain exactly 3 tools', () => {
      const configPath = path.join(__dirname, '../mcp-config.json');
      const config = JSON.parse(fs.readFileSync(configPath, 'utf8'));

      expect(config.tools).toHaveLength(3);
    });

    it('should have correct tool names', () => {
      const configPath = path.join(__dirname, '../mcp-config.json');
      const config = JSON.parse(fs.readFileSync(configPath, 'utf8'));

      const toolNames = config.tools.map(t => t.name);
      expect(toolNames).toContain('check_reputation');
      expect(toolNames).toContain('verify_account');
      expect(toolNames).toContain('get_top_accounts');
    });

    it('should have valid authentication configuration', () => {
      const configPath = path.join(__dirname, '../mcp-config.json');
      const config = JSON.parse(fs.readFileSync(configPath, 'utf8'));

      expect(config.authentication).toBeDefined();
      expect(config.authentication.type).toBe('apiKey');
      expect(config.authentication.header).toBe('X-Payment-Token');
    });

    it('should have all required error codes', () => {
      const configPath = path.join(__dirname, '../mcp-config.json');
      const config = JSON.parse(fs.readFileSync(configPath, 'utf8'));

      const requiredCodes = ['400', '402', '404', '500', '503'];
      requiredCodes.forEach(code => {
        expect(config.error_codes[code]).toBeDefined();
      });
    });
  });
});
