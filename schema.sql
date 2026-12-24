CREATE TABLE movies (
  id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
  title TEXT NOT NULL,
  description TEXT,
  release_year INTEGER,
  duration TEXT,
  genres TEXT[] DEFAULT '{}',
  poster_url TEXT,
  backdrop_url TEXT,
  quality TEXT DEFAULT '1080p',
  is_featured BOOLEAN DEFAULT false,
  views INTEGER DEFAULT 0,
  created_at TIMESTAMP WITH TIME ZONE DEFAULT timezone('utc'::text, now()) NOT NULL
);
CREATE TABLE movie_links (
  id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
  movie_id UUID REFERENCES movies(id) ON DELETE CASCADE NOT NULL,
  platform TEXT NOT NULL,
  link_type TEXT NOT NULL,
  quality TEXT NOT NULL,
  file_size TEXT,
  url TEXT NOT NULL,
  created_at TIMESTAMP WITH TIME ZONE DEFAULT timezone('utc'::text, now()) NOT NULL
);
ALTER TABLE movies ENABLE ROW LEVEL SECURITY;
ALTER TABLE movie_links ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Public can view movies" ON movies FOR SELECT USING (true);
CREATE POLICY "Admins can manage movies" ON movies FOR ALL USING (auth.role() = 'authenticated');
CREATE POLICY "Public can view links" ON movie_links FOR SELECT USING (true);
CREATE POLICY "Admins can manage links" ON movie_links FOR ALL USING (auth.role() = 'authenticated');

-- ADDITIONS (required by the app)
ALTER TABLE movies ADD COLUMN cast_names TEXT[] DEFAULT '{}', ADD COLUMN rating NUMERIC(3,1);

-- Visitors cannot UPDATE movies, so views are counted through this function
CREATE FUNCTION increment_views(movie UUID) RETURNS void LANGUAGE sql SECURITY DEFINER SET search_path = public AS
$$ UPDATE movies SET views = views + 1 WHERE id = movie $$;

-- SECURITY FIX: "authenticated" includes anyone who signs up. Restrict writes to listed admins.
CREATE TABLE admins (user_id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE);
ALTER TABLE admins ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Read own admin row" ON admins FOR SELECT USING (user_id = auth.uid());
DROP POLICY "Admins can manage movies" ON movies;
DROP POLICY "Admins can manage links" ON movie_links;
CREATE POLICY "Admins can manage movies" ON movies FOR ALL USING (EXISTS (SELECT 1 FROM admins WHERE user_id = auth.uid()));
CREATE POLICY "Admins can manage links" ON movie_links FOR ALL USING (EXISTS (SELECT 1 FROM admins WHERE user_id = auth.uid()));
