/**
 * MCP Configuration Validation Script
 * Validates mcp-config.json structure and content
 */

const fs = require('fs');
const path = require('path');

function validateMCPConfig() {
  const configPath = path.join(__dirname, '../mcp-config.json');

  // Check file exists
  if (!fs.existsSync(configPath)) {
    throw new Error('mcp-config.json not found at: ' + configPath);
  }

  // Read and parse JSON
  const configData = fs.readFileSync(configPath, 'utf8');
  let config;

  try {
    config = JSON.parse(configData);
  } catch (error) {
    throw new Error('Invalid JSON syntax: ' + error.message);
  }

  // Validate required top-level fields
  const requiredFields = ['name', 'version', 'tools', 'server', 'authentication'];
  for (const field of requiredFields) {
    if (!config[field]) {
      throw new Error(`Missing required field: ${field}`);
    }
  }

  // Validate name
  if (config.name !== 'trustrank-reputation-oracle') {
    throw new Error(`Invalid name: ${config.name}`);
  }

  // Validate version format
  if (!/^\d+\.\d+\.\d+$/.test(config.version)) {
    throw new Error(`Invalid version format: ${config.version}`);
  }

  // Validate server
  if (!config.server.url || !config.server.description) {
    throw new Error('Server must have url and description');
  }

  // Validate authentication
  if (!config.authentication.type || !config.authentication.header) {
    throw new Error('Authentication must have type and header');
  }

  // Validate tools array
  if (!Array.isArray(config.tools)) {
    throw new Error('tools must be an array');
  }

  if (config.tools.length !== 3) {
    throw new Error(`Expected 3 tools, found ${config.tools.length}`);
  }

  // Validate tool names
  const expectedTools = ['check_reputation', 'verify_account', 'get_top_accounts'];
  const actualTools = config.tools.map(t => t.name);

  for (const expectedTool of expectedTools) {
    if (!actualTools.includes(expectedTool)) {
      throw new Error(`Missing tool: ${expectedTool}`);
    }
  }

  // Validate each tool has required fields
  for (const tool of config.tools) {
    const requiredToolFields = ['name', 'description', 'endpoint', 'method', 'parameters'];
    for (const field of requiredToolFields) {
      if (!tool[field]) {
        throw new Error(`Tool '${tool.name}' missing field: ${field}`);
      }
    }

    // Validate method is GET
    if (tool.method !== 'GET') {
      throw new Error(`Tool '${tool.name}' has invalid method: ${tool.method}`);
    }

    // Validate parameters is an object
    if (typeof tool.parameters !== 'object') {
      throw new Error(`Tool '${tool.name}' parameters must be an object`);
    }
  }

  // Validate error_codes
  if (!config.error_codes) {
    throw new Error('Missing error_codes field');
  }

  const requiredErrorCodes = ['400', '402', '404', '500', '503'];
  for (const code of requiredErrorCodes) {
    if (!config.error_codes[code]) {
      throw new Error(`Missing error code: ${code}`);
    }
  }

  console.log('✓ MCP config validation passed');
  console.log('✓ Name:', config.name);
  console.log('✓ Version:', config.version);
  console.log('✓ Tools:', config.tools.map(t => t.name).join(', '));
  console.log('✓ Server:', config.server.url);
  console.log('✓ Authentication:', config.authentication.type, 'via', config.authentication.header);
  console.log('✓ Error codes:', Object.keys(config.error_codes).join(', '));

  return true;
}

// Run validation if executed directly
if (require.main === module) {
  try {
    validateMCPConfig();
    process.exit(0);
  } catch (error) {
    console.error('✗ MCP config validation failed:', error.message);
    process.exit(1);
  }
}

module.exports = { validateMCPConfig };
