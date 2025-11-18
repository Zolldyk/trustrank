/**
 * DKG Publishing Bridge Server
 *
 * Wraps the OriginTrail DKG SDK (dkg.js) and exposes it as a REST API
 * for Python scripts to publish Knowledge Assets.
 *
 * Usage:
 *   npm install
 *   node server.js
 *
 * Endpoint: POST http://localhost:3000/api/knowledge-assets
 */

const express = require('express');
const cors = require('cors');
const DKG = require('dkg.js');

const app = express();
const PORT = process.env.PORT || 3000;

// Middleware
app.use(cors());
app.use(express.json());

// Initialize DKG SDK
const dkg = new DKG({
    environment: 'development',
    endpoint: 'http://localhost',
    port: 8900,
    blockchain: {
        name: 'hardhat2',
        publicKey: process.env.DKG_PUBLIC_KEY || '0xba2Ef8C82FdF88ac9ca4163b7cAb1A0628d6b936',
        privateKey: process.env.DKG_PRIVATE_KEY || '0x35e66144e44e2afea7a0d2870f7a66c59455145026e8744cfac3c895f603d8ed'
    },
    maxNumberOfRetries: 30,
    frequency: 2,
    contentType: 'all'
});

/**
 * Health check endpoint
 */
app.get('/health', (req, res) => {
    res.json({
        status: 'ok',
        service: 'DKG Publishing Bridge',
        version: '1.0.0',
        dkgEndpoint: 'http://localhost:8900'
    });
});

/**
 * Publish Knowledge Asset endpoint
 *
 * POST /api/knowledge-assets
 * Body: JSON-LD Knowledge Asset
 *
 * Returns: { UAI: "...", status: "published" }
 */
app.post('/api/knowledge-assets', async (req, res) => {
    try {
        const knowledgeAsset = req.body;

        console.log(`[${new Date().toISOString()}] Publishing Knowledge Asset...`);
        console.log(`Asset name: ${knowledgeAsset.name}`);

        const content = {
            public: knowledgeAsset
        };

        // Step 1: Get public assertion ID and size
        const publicAssertionId = await dkg.assertion.getPublicAssertionId(content);
        const publicAssertionSize = await dkg.assertion.getSizeInBytes(content);

        // Step 2: Get bid suggestion
        const bidSuggestion = await dkg.network.getBidSuggestion(
            publicAssertionId,
            publicAssertionSize,
            { epochsNum: 2 }
        );

        console.log(`[${new Date().toISOString()}] Bid suggestion: ${bidSuggestion}`);

        // Step 3: Increase allowance
        await dkg.asset.increaseAllowance(bidSuggestion);
        console.log(`[${new Date().toISOString()}] Allowance increased`);

        // Step 4: Create asset
        const result = await dkg.asset.create(content, { epochsNum: 2 });

        console.log(`[${new Date().toISOString()}] Published successfully`);
        console.log(`UAI: ${result.UAI}`);

        // Return response compatible with Python script
        res.json({
            UAI: result.UAI,
            status: 'published'
        });

    } catch (error) {
        console.error(`[${new Date().toISOString()}] Publishing failed:`, error.message);

        res.status(500).json({
            error: 'Publishing failed',
            message: error.message
        });
    }
});

/**
 * Get Knowledge Asset endpoint
 *
 * GET /api/knowledge-assets/:uai
 */
app.get('/api/knowledge-assets/:uai', async (req, res) => {
    try {
        const { uai } = req.params;

        console.log(`[${new Date().toISOString()}] Retrieving asset: ${uai}`);

        const asset = await dkg.asset.get(uai);

        res.json({
            UAI: uai,
            data: asset
        });

    } catch (error) {
        console.error(`[${new Date().toISOString()}] Retrieval failed:`, error.message);

        res.status(404).json({
            error: 'Asset not found',
            message: error.message
        });
    }
});

// Start server
app.listen(PORT, () => {
    console.log(`==================================================`);
    console.log(`DKG Publishing Bridge Server`);
    console.log(`==================================================`);
    console.log(`Status: Running`);
    console.log(`Port: ${PORT}`);
    console.log(`DKG Endpoint: http://localhost:8900`);
    console.log(`API Endpoint: http://localhost:${PORT}/api/knowledge-assets`);
    console.log(`Health Check: http://localhost:${PORT}/health`);
    console.log(`==================================================`);
    console.log(`Ready to accept publishing requests!`);
});
