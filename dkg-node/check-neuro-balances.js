/**
 * Check Neuroweb Testnet NEURO Balances (Simplified)
 *
 * Checks only NEURO (native token) balances - simpler and more reliable
 */

const { Web3 } = require('web3');

// Neuroweb Testnet RPC endpoint
const NEUROWEB_TESTNET_RPC = 'https://astrosat-parachain-rpc.origin-trail.network';

// Your wallet addresses from .env
const WALLETS = {
  publishingWallet: '0x21C7138Fb046f0469a070a0ADA31EB4350266196',
  managementKey: '0x6d7e1c325cd0F3381B18c356d17abb0c7EfF73d0',
  operationalKey: '0x8B456AD00EAe61Bd1c0a9619c781ddad2473897C'
};

async function checkBalances() {
  console.log('🔍 Checking Neuroweb Testnet NEURO Balances...\n');

  try {
    const web3 = new Web3(NEUROWEB_TESTNET_RPC);

    let allFunded = true;

    for (const [name, address] of Object.entries(WALLETS)) {
      console.log(`\n${name}: ${address}`);
      console.log('─'.repeat(70));

      // Check NEURO balance (native token)
      const neuroBalance = await web3.eth.getBalance(address);
      const neuroFormatted = web3.utils.fromWei(neuroBalance, 'ether');

      console.log(`  NEURO: ${neuroFormatted} NEURO`);

      // Funding status
      const hasNeuro = parseFloat(neuroFormatted) > 0;

      if (hasNeuro) {
        console.log(`  ✅ Wallet has NEURO`);
      } else {
        console.log(`  ❌ Wallet is EMPTY - needs NEURO tokens`);
        allFunded = false;
      }
    }

    console.log('\n' + '='.repeat(70));

    if (allFunded) {
      console.log('\n✅ All wallets have NEURO tokens!');
      console.log('\n⚠️  NOTE: This script only checks NEURO (native) tokens.');
      console.log('   Your publishing wallet also needs TRAC tokens to publish to DKG.');
      console.log('   Get TRAC from the faucet after funding with NEURO.\n');
    } else {
      console.log('\n❌ Some wallets are empty!');
      console.log('\n📝 Next Steps:');
      console.log('   1. Visit the Neuroweb testnet faucet:');
      console.log('      https://faucet.origin-trail.network/');
      console.log('   2. Fund each wallet address listed above');
      console.log('   3. Request both NEURO and TRAC for the publishing wallet');
      console.log('   4. Request only NEURO for management and operational keys');
      console.log('   5. Wait ~30 seconds for transactions to confirm');
      console.log('   6. Re-run this script to verify balances\n');
    }

  } catch (error) {
    console.error('❌ Error checking balances:', error.message);
    console.error('\nTroubleshooting:');
    console.error('  - Check internet connection');
    console.error('  - Verify Neuroweb RPC is accessible');
    console.error('  - Try again in a few moments');
  }
}

checkBalances();
