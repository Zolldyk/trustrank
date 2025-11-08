#!/usr/bin/env node

// Test DKG Connection Script
// This tests connectivity to the NeuroWeb testnet DKG Engine

import DKG from 'dkg.js';

const nodeUrl = 'https://v6-pegasus-node-02.origin-trail.network:8900';
const blockchain = 'otp:20430';
const walletPrivateKey = '0x519dc9e8352cd8f142ac1d08208d4a6cc5a1b782cc5614305a56b1c77186f849';

console.log('🔍 Testing DKG Connection...\n');
console.log('Configuration:');
console.log(`  Node URL: ${nodeUrl}`);
console.log(`  Blockchain: ${blockchain}`);
console.log(`  Wallet: ${walletPrivateKey.substring(0, 10)}...\n`);

try {
  // Initialize DKG client
  const dkg = new DKG({
    endpoint: nodeUrl,
    blockchain: {
      name: blockchain,
      publicKey: '0x21C7138Fb046f0469a070a0ADA31EB4350266196',
      privateKey: walletPrivateKey,
    },
  });

  console.log('✅ DKG client initialized');
  console.log('📊 Testing node info endpoint...');

  // Test basic connectivity
  const info = await dkg.node.info();
  console.log('\n✅ Successfully connected to DKG node!');
  console.log('Node Information:');
  console.log(JSON.stringify(info, null, 2));

  console.log('\n🎉 DKG connection test PASSED!');
  console.log('\nYou can now create Knowledge Assets.');

} catch (error) {
  console.error('\n❌ DKG connection test FAILED!');
  console.error('Error:', error.message);
  console.error('\nFull error:', error);
  process.exit(1);
}
