/**
 * API Integration Tests
 * Tests for TrustRank API endpoints using Supertest
 */

const request = require('supertest');
const app = require('../server');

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
});
