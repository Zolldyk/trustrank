/**
 * API Integration Tests
 * Tests for TrustRank API endpoints using Supertest
 */

const request = require('supertest');
const fs = require('fs');
const path = require('path');
const app = require('../server');

// Load valid payment token from payment-tokens.json for tests
const tokensPath = path.join(__dirname, '../../mock-data/payment-tokens.json');
const tokensData = JSON.parse(fs.readFileSync(tokensPath, 'utf8'));
const validToken = tokensData.tokens.find(t => t.valid === true).token;
const invalidToken = tokensData.tokens.find(t => t.valid === false)?.token || 'invalid-test-token';

describe('TrustRank API Server', () => {
  describe('GET /health', () => {
    it('should return 200 OK with status information', async () => {
      const res = await request(app)
        .get('/health')
        .expect(200)
        .expect('Content-Type', /json/);

      expect(res.body).toHaveProperty('status', 'ok');
      expect(res.body).toHaveProperty('service', 'TrustRank API');
      expect(res.body).toHaveProperty('timestamp');
    });
  });

  describe('GET /', () => {
    it('should return 200 OK with API information', async () => {
      const res = await request(app)
        .get('/')
        .expect(200)
        .expect('Content-Type', /json/);

      expect(res.body).toHaveProperty('message', 'TrustRank API Server');
      expect(res.body).toHaveProperty('version');
      expect(res.body).toHaveProperty('endpoints');
    });
  });

  describe('x402 Payment Token Validation', () => {
    describe('GET /reputation without token', () => {
      it('should return 402 Payment Required', async () => {
        const res = await request(app)
          .get('/reputation/twitter/@test')
          .expect(402);

        expect(res.body).toHaveProperty('error', 'Payment Required');
        expect(res.body).toHaveProperty('message', 'Include X-Payment-Token header');
        expect(res.body).toHaveProperty('statusCode', 402);
        expect(res.body).toHaveProperty('details');
        expect(res.body.details).toHaveProperty('cost', '$0.01');
      });
    });

    describe('GET /reputation with invalid token', () => {
      it('should return 402 for completely invalid token', async () => {
        const res = await request(app)
          .get('/reputation/twitter/@test')
          .set('X-Payment-Token', 'invalid-token-12345')
          .expect(402);

        expect(res.body).toHaveProperty('error', 'Payment Required');
        expect(res.body).toHaveProperty('message', 'Invalid payment token');
        expect(res.body).toHaveProperty('statusCode', 402);
      });

      it('should return 402 for empty string token', async () => {
        const res = await request(app)
          .get('/reputation/twitter/@test')
          .set('X-Payment-Token', '')
          .expect(402);

        expect(res.body).toHaveProperty('error', 'Payment Required');
        expect(res.body).toHaveProperty('message', 'Include X-Payment-Token header');
      });

      it('should return 402 for token marked valid:false in JSON', async () => {
        if (invalidToken) {
          const res = await request(app)
            .get('/reputation/twitter/@test')
            .set('X-Payment-Token', invalidToken)
            .expect(402);

          expect(res.body).toHaveProperty('error', 'Payment Required');
          expect(res.body).toHaveProperty('message', 'Invalid payment token');
        }
      });
    });

    describe('GET /verify without token', () => {
      it('should return 402 Payment Required', async () => {
        const res = await request(app)
          .get('/verify/twitter/@test')
          .expect(402);

        expect(res.body).toHaveProperty('error', 'Payment Required');
      });
    });

    describe('GET /top-accounts without token', () => {
      it('should return 402 Payment Required', async () => {
        const res = await request(app)
          .get('/top-accounts?platform=twitter')
          .expect(402);

        expect(res.body).toHaveProperty('error', 'Payment Required');
      });
    });

    describe('GET /health without token', () => {
      it('should return 200 OK (health check bypasses payment middleware)', async () => {
        const res = await request(app)
          .get('/health')
          .expect(200);

        expect(res.body).toHaveProperty('status', 'ok');
      });
    });
  });

  describe('Input Validation', () => {
    describe('Platform validation', () => {
      it('should return 400 for invalid platform "instagram"', async () => {
        const res = await request(app)
          .get('/reputation/instagram/@test')
          .set('X-Payment-Token', validToken)
          .expect(400);

        expect(res.body.error).toBe('Bad Request');
        expect(res.body.message).toContain('Invalid platform');
        expect(res.body.statusCode).toBe(400);
      });

      it('should return 400 for invalid platform "facebook"', async () => {
        const res = await request(app)
          .get('/reputation/facebook/@test')
          .set('X-Payment-Token', validToken)
          .expect(400);

        expect(res.body.error).toBe('Bad Request');
        expect(res.body.message).toContain('Invalid platform');
      });
    });

    describe('Account ID validation', () => {
      it('should return 400 for SQL injection characters (single quote)', async () => {
        const res = await request(app)
          .get("/reputation/twitter/@test'; DROP TABLE--")
          .set('X-Payment-Token', validToken)
          .expect(400);

        expect(res.body.error).toBe('Bad Request');
        expect(res.body.message).toContain('dangerous characters');
        expect(res.body.statusCode).toBe(400);
      });

      it('should return 400 for SQL injection characters (semicolon)', async () => {
        const res = await request(app)
          .get('/reputation/twitter/@test;SELECT')
          .set('X-Payment-Token', validToken)
          .expect(400);

        expect(res.body.error).toBe('Bad Request');
        expect(res.body.message).toContain('dangerous characters');
      });

      it('should return 400 for account_id exceeding 100 characters', async () => {
        const longAccountId = '@' + 'a'.repeat(100); // 101 characters total
        const res = await request(app)
          .get(`/reputation/twitter/${longAccountId}`)
          .set('X-Payment-Token', validToken)
          .expect(400);

        expect(res.body.error).toBe('Bad Request');
        expect(res.body.message).toContain('100 characters');
        expect(res.body.statusCode).toBe(400);
      });

      it('should return 400 for invalid characters in account_id', async () => {
        const res = await request(app)
          .get('/reputation/twitter/invalid$account')
          .set('X-Payment-Token', validToken)
          .expect(400);

        expect(res.body.error).toBe('Bad Request');
        expect(res.body.message).toContain('Invalid account_id format');
      });
    });

    describe('Threshold validation', () => {
      it('should return 400 for threshold > 1', async () => {
        const res = await request(app)
          .get('/verify/twitter/@test?threshold=1.5')
          .set('X-Payment-Token', validToken)
          .expect(400);

        expect(res.body.error).toBe('Bad Request');
        expect(res.body.message).toContain('Invalid threshold');
        expect(res.body.statusCode).toBe(400);
      });

      it('should return 400 for threshold < 0', async () => {
        const res = await request(app)
          .get('/verify/twitter/@test?threshold=-0.5')
          .set('X-Payment-Token', validToken)
          .expect(400);

        expect(res.body.error).toBe('Bad Request');
        expect(res.body.message).toContain('Invalid threshold');
      });

      it('should return 400 for non-numeric threshold', async () => {
        const res = await request(app)
          .get('/verify/twitter/@test?threshold=abc')
          .set('X-Payment-Token', validToken)
          .expect(400);

        expect(res.body.error).toBe('Bad Request');
        expect(res.body.message).toContain('Invalid threshold');
      });
    });

    describe('Limit validation', () => {
      it('should return 400 for limit > 100', async () => {
        const res = await request(app)
          .get('/top-accounts?platform=twitter&limit=200')
          .set('X-Payment-Token', validToken)
          .expect(400);

        expect(res.body.error).toBe('Bad Request');
        expect(res.body.message).toContain('Invalid limit');
        expect(res.body.statusCode).toBe(400);
      });

      it('should return 400 for limit < 1', async () => {
        const res = await request(app)
          .get('/top-accounts?platform=twitter&limit=0')
          .set('X-Payment-Token', validToken)
          .expect(400);

        expect(res.body.error).toBe('Bad Request');
        expect(res.body.message).toContain('Invalid limit');
      });

      it('should return 400 for non-integer limit', async () => {
        const res = await request(app)
          .get('/top-accounts?platform=twitter&limit=abc')
          .set('X-Payment-Token', validToken)
          .expect(400);

        expect(res.body.error).toBe('Bad Request');
        expect(res.body.message).toContain('integer');
      });

      it('should return 400 for negative limit', async () => {
        const res = await request(app)
          .get('/top-accounts?platform=twitter&limit=-5')
          .set('X-Payment-Token', validToken)
          .expect(400);

        expect(res.body.error).toBe('Bad Request');
        expect(res.body.message).toContain('Invalid limit');
      });
    });
  });

  describe('Error Handling', () => {
    describe('404 Not Found', () => {
      it('should return 404 with consistent format for non-existent account', async () => {
        const res = await request(app)
          .get('/reputation/twitter/@unknownuser123456789')
          .set('X-Payment-Token', validToken)
          .expect(404);

        expect(res.body.error).toBe('Not Found');
        expect(res.body.message).toContain('not found');
        expect(res.body.statusCode).toBe(404);
      });

      it('should return 404 for non-existent account in verify endpoint', async () => {
        const res = await request(app)
          .get('/verify/twitter/@unknownuser123456789')
          .set('X-Payment-Token', validToken)
          .expect(404);

        expect(res.body.error).toBe('Not Found');
        expect(res.body.message).toContain('not found');
        expect(res.body.statusCode).toBe(404);
      });
    });

    describe('Error response format consistency', () => {
      it('should have consistent error format for 400 errors', async () => {
        const res = await request(app)
          .get('/reputation/facebook/@test')
          .set('X-Payment-Token', validToken)
          .expect(400);

        // All errors must have these three fields
        expect(res.body).toHaveProperty('error');
        expect(res.body).toHaveProperty('message');
        expect(res.body).toHaveProperty('statusCode');
        expect(typeof res.body.error).toBe('string');
        expect(typeof res.body.message).toBe('string');
        expect(typeof res.body.statusCode).toBe('number');
      });

      it('should have consistent error format for 402 errors', async () => {
        const res = await request(app)
          .get('/reputation/twitter/@test')
          .expect(402);

        expect(res.body).toHaveProperty('error');
        expect(res.body).toHaveProperty('message');
        expect(res.body).toHaveProperty('statusCode');
        expect(res.body.statusCode).toBe(402);
      });

      it('should have consistent error format for 404 errors', async () => {
        const res = await request(app)
          .get('/reputation/twitter/@unknownuser123456789')
          .set('X-Payment-Token', validToken)
          .expect(404);

        expect(res.body).toHaveProperty('error');
        expect(res.body).toHaveProperty('message');
        expect(res.body).toHaveProperty('statusCode');
        expect(res.body.statusCode).toBe(404);
      });
    });
  });

  describe('GET /reputation/:platform/:account_id', () => {
    it('should return 400 for invalid platform', async () => {
      const res = await request(app)
        .get('/reputation/invalid_platform/@test_user')
        .set('X-Payment-Token', validToken)
        .expect(400);

      expect(res.body).toHaveProperty('error', 'Bad Request');
    });

    it('should return 400 for invalid account_id format', async () => {
      const res = await request(app)
        .get('/reputation/twitter/invalid$account')
        .set('X-Payment-Token', validToken)
        .expect(400);

      expect(res.body.error).toBe('Bad Request');
    });

    it('should return 404 for non-existent account', async () => {
      const res = await request(app)
        .get('/reputation/twitter/@nonexistent_12345')
        .set('X-Payment-Token', validToken)
        .expect(404);

      expect(res.body.error).toBe('Not Found');
    });
  });

  describe('GET /verify/:platform/:account_id', () => {
    it('should return 400 for invalid platform', async () => {
      const res = await request(app)
        .get('/verify/invalid_platform/@test_user')
        .set('X-Payment-Token', validToken)
        .expect(400);

      expect(res.body.error).toBe('Bad Request');
    });

    it('should return 400 for invalid threshold', async () => {
      const res = await request(app)
        .get('/verify/twitter/@test_user?threshold=2.0')
        .set('X-Payment-Token', validToken)
        .expect(400);

      expect(res.body.error).toBe('Bad Request');
    });

    it('should return 404 for non-existent account', async () => {
      const res = await request(app)
        .get('/verify/twitter/@nonexistent_12345?threshold=0.5')
        .set('X-Payment-Token', validToken)
        .expect(404);

      expect(res.body.error).toBe('Not Found');
    });
  });

  describe('GET /top-accounts', () => {
    it('should return 400 when platform parameter is missing', async () => {
      const res = await request(app)
        .get('/top-accounts')
        .set('X-Payment-Token', validToken)
        .expect(400);

      expect(res.body.error).toBe('Bad Request');
      expect(res.body.message).toContain('Platform query parameter is required');
    });

    it('should return 400 for invalid platform', async () => {
      const res = await request(app)
        .get('/top-accounts?platform=invalid_platform')
        .set('X-Payment-Token', validToken)
        .expect(400);

      expect(res.body.error).toBe('Bad Request');
    });

    it('should return 400 for invalid limit (>100)', async () => {
      const res = await request(app)
        .get('/top-accounts?platform=twitter&limit=200')
        .set('X-Payment-Token', validToken)
        .expect(400);

      expect(res.body.error).toBe('Bad Request');
    });

    it('should return array for valid request', async () => {
      const res = await request(app)
        .get('/top-accounts?platform=twitter&limit=10')
        .set('X-Payment-Token', validToken)
        .expect(200);

      expect(Array.isArray(res.body)).toBe(true);
    });
  });

  describe('404 Handler', () => {
    it('should return 404 for non-existent routes', async () => {
      const res = await request(app)
        .get('/nonexistent')
        .expect(404);

      expect(res.body.error).toBe('Not Found');
      expect(res.body.statusCode).toBe(404);
    });
  });
});
