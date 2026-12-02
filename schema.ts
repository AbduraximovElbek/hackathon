import { pgTable, serial, text, timestamp, integer, primaryKey, index } from "drizzle-orm/pg-core";

export const users = pgTable("users", {
  id: serial().primaryKey(),
  fullName: text("full_name").notNull(),
  email: text().notNull().unique(),
  phone: text().notNull().default(""),
  telegram: text().notNull().default(""),
  city: text().notNull().default("Urganch"),
  bio: text().notNull().default(""),
  passwordHash: text("password_hash").notNull(),
  createdAt: timestamp("created_at").defaultNow().notNull(),
});

export const sessions = pgTable("sessions", {
  token: text().primaryKey(),
  userId: integer("user_id").notNull().references(() => users.id, { onDelete: "cascade" }),
  expiresAt: timestamp("expires_at").notNull(),
  createdAt: timestamp("created_at").defaultNow().notNull(),
});

export const books = pgTable(
  "books",
  {
    id: serial().primaryKey(),
    title: text().notNull(),
    author: text().notNull(),
    category: text().notNull(),
    condition: text().notNull(),
    location: text().notNull().default(""),
    wishlist: text().notNull().default(""),
    badgeText: text("badge_text").notNull().default("Yangi e'lon"),
    coverIdx: integer("cover_idx").notNull().default(0),
    rating: text().notNull().default("5.0"),
    reviews: integer().notNull().default(0),
    // Demo kitoblarda egasi ro'yxatdan o'tgan foydalanuvchi emas, shuning uchun nullable
    ownerId: integer("owner_id").references(() => users.id, { onDelete: "cascade" }),
    ownerName: text("owner_name").notNull(),
    createdAt: timestamp("created_at").defaultNow().notNull(),
  },
  (t) => [index("books_owner_idx").on(t.ownerId)],
);

export const likes = pgTable(
  "likes",
  {
    userId: integer("user_id").notNull().references(() => users.id, { onDelete: "cascade" }),
    bookId: integer("book_id").notNull().references(() => books.id, { onDelete: "cascade" }),
    createdAt: timestamp("created_at").defaultNow().notNull(),
  },
  (t) => [primaryKey({ columns: [t.userId, t.bookId] })],
);

export const swaps = pgTable(
  "swaps",
  {
    id: serial().primaryKey(),
    requesterId: integer("requester_id").notNull().references(() => users.id, { onDelete: "cascade" }),
    targetBookId: integer("target_book_id").references(() => books.id, { onDelete: "set null" }),
    targetTitle: text("target_title").notNull(),
    ownerId: integer("owner_id").references(() => users.id, { onDelete: "cascade" }),
    ownerName: text("owner_name").notNull(),
    offeredBookId: integer("offered_book_id").references(() => books.id, { onDelete: "set null" }),
    offeredTitle: text("offered_title").notNull(),
    note: text().notNull().default(""),
    status: text().notNull().default("Javob kutilmoqda"),
    createdAt: timestamp("created_at").defaultNow().notNull(),
  },
  (t) => [index("swaps_requester_idx").on(t.requesterId), index("swaps_owner_idx").on(t.ownerId)],
);

export const charityProjects = pgTable("charity_projects", {
  id: serial().primaryKey(),
  title: text().notNull(),
  organizer: text().notNull(),
  description: text().notNull(),
  collected: integer().notNull().default(0),
  goal: integer().notNull(),
  tag: text().notNull(),
});

export const donations = pgTable("donations", {
  id: serial().primaryKey(),
  userId: integer("user_id").notNull().references(() => users.id, { onDelete: "cascade" }),
  projectId: integer("project_id").notNull().references(() => charityProjects.id, { onDelete: "cascade" }),
  createdAt: timestamp("created_at").defaultNow().notNull(),
});


