/**
 * Check Neuroweb Testnet Wallet Balances
 *
 * Checks NEURO and TRAC token balances for DKG node wallets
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

// TRAC token contract address on Neuroweb Testnet
const TRAC_TOKEN_ADDRESS = '0xaA7a9CA87d3694B5755f213B5D04094b8d0F0A6F';

// ERC20 ABI (minimal - just balanceOf)
const ERC20_ABI = [
  {
    constant: true,
    inputs: [{ name: '_owner', type: 'address' }],
    name: 'balanceOf',
    outputs: [{ name: 'balance', type: 'uint256' }],
    type: 'function'
  }
];

async function checkBalances() {
  console.log('🔍 Checking Neuroweb Testnet Wallet Balances...\n');

  try {
    const web3 = new Web3(NEUROWEB_TESTNET_RPC);
    const tracContract = new web3.eth.Contract(ERC20_ABI, TRAC_TOKEN_ADDRESS);

    for (const [name, address] of Object.entries(WALLETS)) {
      console.log(`\n${name}: ${address}`);
      console.log('─'.repeat(70));

      // Check NEURO balance (native token)
      const neuroBalance = await web3.eth.getBalance(address);
      const neuroFormatted = web3.utils.fromWei(neuroBalance, 'ether');

      // Check TRAC balance
      const tracBalance = await tracContract.methods.balanceOf(address).call();
      const tracFormatted = web3.utils.fromWei(tracBalance, 'ether');

      console.log(`  NEURO: ${neuroFormatted} NEURO`);
      console.log(`  TRAC:  ${tracFormatted} TRAC`);

      // Funding status
      const hasNeuro = parseFloat(neuroFormatted) > 0;
      const hasTrac = parseFloat(tracFormatted) > 0;

      if (name === 'publishingWallet') {
        if (hasNeuro && hasTrac) {
          console.log(`  ✅ Publishing wallet properly funded`);
        } else {
          console.log(`  ❌ Publishing wallet needs: ${!hasNeuro ? 'NEURO ' : ''}${!hasTrac ? 'TRAC' : ''}`);
        }
      } else {
        if (hasNeuro) {
          console.log(`  ✅ Wallet funded`);
        } else {
          console.log(`  ❌ Wallet needs NEURO`);
        }
      }
    }

    console.log('\n' + '='.repeat(70));
    console.log('\n📝 Next Steps:');
    console.log('   1. If wallets are empty, use the testnet faucet:');
    console.log('      https://faucet.origin-trail.network/');
    console.log('   2. Fund each wallet with both NEURO and TRAC (publishing wallet)');
    console.log('   3. Fund operational and management keys with NEURO only');
    console.log('   4. Wait ~30 seconds for transactions to confirm');
    console.log('   5. Re-run this script to verify balances\n');

  } catch (error) {
    console.error('❌ Error checking balances:', error.message);
    console.error('\nTroubleshooting:');
    console.error('  - Ensure web3 is installed: npm install web3');
    console.error('  - Check internet connection');
    console.error('  - Verify Neuroweb RPC is accessible');
  }
}

checkBalances();
