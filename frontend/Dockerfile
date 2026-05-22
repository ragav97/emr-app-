FROM node:20-alpine
WORKDIR /app
COPY package*.json ./
# Add the legacy flag here to bypass strict version conflicts
RUN npm install --legacy-peer-deps
COPY . .
# Expose the standard Vite/React port
EXPOSE 5173 3000
# Run the dev server
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]