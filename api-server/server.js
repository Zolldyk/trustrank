/**
 * TrustRank API Server
 * Express.js server for reputation query endpoints
 */

const express = require('express');
const app = express();

// Middleware
app.use(express.json());

// Health check endpoint
app.get('/health', async (req, res) => {
  try {
    res.status(200).json({
      status: 'ok',
      service: 'TrustRank API',
      timestamp: new Date().toISOString()
    });
  } catch (error) {
    res.status(500).json({
      status: 'error',
      message: error.message
    });
  }
});

// Root endpoint
app.get('/', async (req, res) => {
  try {
    res.status(200).json({
      message: 'TrustRank API Server',
      version: '1.0.0',
      endpoints: {
        health: '/health'
      }
    });
  } catch (error) {
    res.status(500).json({
      status: 'error',
      message: error.message
    });
  }
});

// Export app for testing (don't start server if imported)
if (require.main === module) {
  const PORT = process.env.PORT || 3000;
  app.listen(PORT, () => {
    console.log(`TrustRank API Server running on port ${PORT}`);
  });
}

module.exports = app;
