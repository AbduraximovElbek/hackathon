CREATE TABLE "books" (
	"id" serial PRIMARY KEY,
	"title" text NOT NULL,
	"author" text NOT NULL,
	"category" text NOT NULL,
	"condition" text NOT NULL,
	"location" text DEFAULT '' NOT NULL,
	"wishlist" text DEFAULT '' NOT NULL,
	"badge_text" text DEFAULT 'Yangi e''lon' NOT NULL,
	"cover_idx" integer DEFAULT 0 NOT NULL,
	"rating" text DEFAULT '5.0' NOT NULL,
	"reviews" integer DEFAULT 0 NOT NULL,
	"owner_id" integer,
	"owner_name" text NOT NULL,
	"created_at" timestamp DEFAULT now() NOT NULL
);
--> statement-breakpoint
CREATE TABLE "charity_projects" (
	"id" serial PRIMARY KEY,
	"title" text NOT NULL,
	"organizer" text NOT NULL,
	"description" text NOT NULL,
	"collected" integer DEFAULT 0 NOT NULL,
	"goal" integer NOT NULL,
	"tag" text NOT NULL
);
--> statement-breakpoint
CREATE TABLE "donations" (
	"id" serial PRIMARY KEY,
	"user_id" integer NOT NULL,
	"project_id" integer NOT NULL,
	"created_at" timestamp DEFAULT now() NOT NULL
);
--> statement-breakpoint
CREATE TABLE "likes" (
	"user_id" integer,
	"book_id" integer,
	"created_at" timestamp DEFAULT now() NOT NULL,
	CONSTRAINT "likes_pkey" PRIMARY KEY("user_id","book_id")
);
--> statement-breakpoint
CREATE TABLE "sessions" (
	"token" text PRIMARY KEY,
	"user_id" integer NOT NULL,
	"expires_at" timestamp NOT NULL,
	"created_at" timestamp DEFAULT now() NOT NULL
);
--> statement-breakpoint
CREATE TABLE "swaps" (
	"id" serial PRIMARY KEY,
	"requester_id" integer NOT NULL,
	"target_book_id" integer,
	"target_title" text NOT NULL,
	"owner_id" integer,
	"owner_name" text NOT NULL,
	"offered_book_id" integer,
	"offered_title" text NOT NULL,
	"note" text DEFAULT '' NOT NULL,
	"status" text DEFAULT 'Javob kutilmoqda' NOT NULL,
	"created_at" timestamp DEFAULT now() NOT NULL
);
--> statement-breakpoint
CREATE TABLE "users" (
	"id" serial PRIMARY KEY,
	"full_name" text NOT NULL,
	"email" text NOT NULL UNIQUE,
	"phone" text DEFAULT '' NOT NULL,
	"telegram" text DEFAULT '' NOT NULL,
	"city" text DEFAULT 'Urganch' NOT NULL,
	"bio" text DEFAULT '' NOT NULL,
	"password_hash" text NOT NULL,
	"created_at" timestamp DEFAULT now() NOT NULL
);
--> statement-breakpoint
CREATE INDEX "books_owner_idx" ON "books" ("owner_id");--> statement-breakpoint
CREATE INDEX "swaps_requester_idx" ON "swaps" ("requester_id");--> statement-breakpoint
CREATE INDEX "swaps_owner_idx" ON "swaps" ("owner_id");--> statement-breakpoint
ALTER TABLE "books" ADD CONSTRAINT "books_owner_id_users_id_fkey" FOREIGN KEY ("owner_id") REFERENCES "users"("id") ON DELETE CASCADE;--> statement-breakpoint
ALTER TABLE "donations" ADD CONSTRAINT "donations_user_id_users_id_fkey" FOREIGN KEY ("user_id") REFERENCES "users"("id") ON DELETE CASCADE;--> statement-breakpoint
ALTER TABLE "donations" ADD CONSTRAINT "donations_project_id_charity_projects_id_fkey" FOREIGN KEY ("project_id") REFERENCES "charity_projects"("id") ON DELETE CASCADE;--> statement-breakpoint
ALTER TABLE "likes" ADD CONSTRAINT "likes_user_id_users_id_fkey" FOREIGN KEY ("user_id") REFERENCES "users"("id") ON DELETE CASCADE;--> statement-breakpoint
ALTER TABLE "likes" ADD CONSTRAINT "likes_book_id_books_id_fkey" FOREIGN KEY ("book_id") REFERENCES "books"("id") ON DELETE CASCADE;--> statement-breakpoint
ALTER TABLE "sessions" ADD CONSTRAINT "sessions_user_id_users_id_fkey" FOREIGN KEY ("user_id") REFERENCES "users"("id") ON DELETE CASCADE;--> statement-breakpoint
ALTER TABLE "swaps" ADD CONSTRAINT "swaps_requester_id_users_id_fkey" FOREIGN KEY ("requester_id") REFERENCES "users"("id") ON DELETE CASCADE;--> statement-breakpoint
ALTER TABLE "swaps" ADD CONSTRAINT "swaps_target_book_id_books_id_fkey" FOREIGN KEY ("target_book_id") REFERENCES "books"("id") ON DELETE SET NULL;--> statement-breakpoint
ALTER TABLE "swaps" ADD CONSTRAINT "swaps_owner_id_users_id_fkey" FOREIGN KEY ("owner_id") REFERENCES "users"("id") ON DELETE CASCADE;--> statement-breakpoint
ALTER TABLE "swaps" ADD CONSTRAINT "swaps_offered_book_id_books_id_fkey" FOREIGN KEY ("offered_book_id") REFERENCES "books"("id") ON DELETE SET NULL;